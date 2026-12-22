package demo.controller;

import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;
import demo.service.SiteService;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.HttpServlet;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.sql.SQLIntegrityConstraintViolationException;
import java.util.*;
import java.util.regex.Pattern;

@WebServlet("/api/*")
public class Api extends HttpServlet {
    private static final Gson GSON = new Gson();
    private static final int MAX_BODY = 2 * 1024 * 1024;
    private final String site = System.getenv("SITE");
    private final String platform = System.getenv("PLATFORM_URL");
    private final String internalKey = System.getenv("INTERNAL_KEY");
    private final String publicUrl = System.getenv("PUBLIC_URL");
    private final Set<String> origins = new HashSet<>(Arrays.asList(
            Objects.toString(System.getenv("ALLOWED_ORIGINS"), "").split(",")));

    private enum Resource {
        SESSION("/session", "GET, POST, DELETE"),
        ACCOUNTS("/accounts", "GET, POST, DELETE"),
        ACCOUNT_STATUS("/accounts/status", "PUT"),
        APPLICATIONS("/merchant-applications", "GET, POST"),
        APPLICATION_SELF("/merchant-applications/me", "GET"),
        APPLICATION_REVIEW("/merchant-applications/\\d+/approval", "PUT"),
        ADVERTISER_LINK("/shop-advertisers", "POST"),
        ADVERTISER_AUTH("/shop-advertiser-authorization", "GET"),
        CATALOG("/products", "GET, POST"),
        ITEM("/products/\\d+", "GET, PATCH, DELETE"),
        IMAGE("/products/\\d+/image", "GET"),
        BROWSING("/browsing-events", "POST"),
        ADS("/ads", "POST");

        private final Pattern path;
        private final String methods;

        Resource(String path, String methods) {
            this.path = Pattern.compile(path);
            this.methods = methods;
        }

        boolean allows(String method) {
            return List.of(methods.split(", ")).contains(method);
        }
    }

    @Override
    protected void service(HttpServletRequest q, HttpServletResponse r) throws IOException {
        r.setCharacterEncoding(StandardCharsets.UTF_8.name());
        r.setHeader("Cache-Control", "no-store");
        r.setHeader("Vary", "Origin");
        try {
            String origin = q.getHeader("Origin");
            if (origin != null) {
                if (!origins.contains(origin)) throw new SecurityException("来源未授权");
                r.setHeader("Access-Control-Allow-Origin", origin);
                r.setHeader("Access-Control-Allow-Credentials", "true");
            }

            String method = q.getMethod();
            String path = Objects.toString(q.getPathInfo(), "");
            Resource resource = Arrays.stream(Resource.values())
                    .filter(candidate -> candidate.path.matcher(path).matches())
                    .findFirst().orElseThrow(Api::notFound);
            String allow = resource.methods + ", OPTIONS";
            if ("OPTIONS".equals(method)) {
                r.setHeader("Allow", allow);
                r.setHeader("Access-Control-Allow-Methods", allow);
                r.setHeader("Access-Control-Allow-Headers", "Content-Type");
                r.setStatus(204);
                return;
            }
            if (!resource.allows(method)) {
                r.setHeader("Allow", allow);
                throw new ApiError(405, "此资源不支持该请求方法");
            }

            if (resource == Resource.SESSION && "GET".equals(method)) {
                requireSameSite(q);
                if (!uid(q).isEmpty()) {
                    try (var data = new SiteService()) { refreshSession(q, data); }
                }
                json(r, 200, session(q));
                return;
            }
            if (resource == Resource.SESSION && "DELETE".equals(method)) {
                requireSameSite(q);
                var current = q.getSession(false);
                if (current != null) current.invalidate();
                r.setStatus(204);
                return;
            }

            JsonObject body = "GET".equals(method) || "DELETE".equals(method) ? new JsonObject() : input(q);
            try (var data = new SiteService()) {
                refreshSession(q, data);
                if (resource == Resource.ADS || resource == Resource.BROWSING) {
                    forward(resource, q, r, path, body, data);
                } else {
                    dispatchLocal(resource, q, r, path, method, body, data);
                }
            }
        } catch (ApiError error) {
            json(r, error.status, Map.of("error", error.getMessage()));
        } catch (SecurityException error) {
            json(r, 403, Map.of("error", error.getMessage()));
        } catch (JsonParseException error) {
            json(r, 400, Map.of("error", "请求必须包含有效的 JSON 对象"));
        } catch (IllegalArgumentException error) {
            json(r, 400, Map.of("error", Objects.toString(error.getMessage(), "请求参数无效")));
        } catch (SQLIntegrityConstraintViolationException error) {
            if (error.getErrorCode() == 1062) {
                json(r, 409, Map.of("error", "该手机号或账号已在本站注册"));
            } else {
                log("Database constraint failed", error);
                json(r, 500, Map.of("error", "服务器暂时无法处理请求"));
            }
        } catch (Exception error) {
            log("API request failed", error);
            json(r, 500, Map.of("error", "服务器暂时无法处理请求"));
        }
    }

    private void dispatchLocal(Resource resource, HttpServletRequest q, HttpServletResponse r, String path,
                               String method, JsonObject body, SiteService data) throws Exception {
        String id = segment(path, 2);
        switch (resource) {
            case SESSION -> {
                requireSameSite(q);
                var account = data.login(required(body, "username"), required(body, "password"));
                if ("admin".equals(optional(body,"loginMode")) && !"admin".equals(account.get("role")))
                    throw new SecurityException("请使用商城管理员账号");
                var previous = q.getSession(false);
                if (previous != null) previous.invalidate();
                var current = q.getSession();
                current.setAttribute("uid", account.get("username"));
                current.setAttribute("role", account.get("role"));
                current.setAttribute("phone", account.get("phone"));
                current.setAttribute("version", account.get("session_version").toString());
                created(r, path, session(q));
            }
            case ACCOUNTS -> {
                requireSameSite(q);
                if ("GET".equals(method)) {
                    require(q,"admin");
                    json(r,200,data.accounts());
                } else if ("DELETE".equals(method)) {
                    require(q,"admin");
                    data.updateAccountState(requiredValue(q.getParameter("phone"),"phone"),"delete");
                    r.setStatus(204);
                } else {
                    String password=required(body,"password");
                    String role=Objects.toString(text(body,"role"),"user");
                    // Legacy ordinary-user clients omit the confirmation; new forms always send it.
                    if ((body.has("role") || body.has("confirmPassword")) && !password.equals(text(body,"confirmPassword")))
                        throw new IllegalArgumentException("两次密码不一致");
                    String state=data.register(required(body,"username"),password,required(body,"phone"),role);
                    json(r,201,Map.of("ok",true,"role","user","application_status",state));
                }
            }
            case ACCOUNT_STATUS -> {
                requireSameSite(q); require(q,"admin");
                if (body.has("role")) throw new IllegalArgumentException("不允许直接修改角色");
                String action=required(body,"action");
                if (!List.of("enable","disable").contains(action)) throw new IllegalArgumentException("仅允许禁用或恢复");
                data.updateAccountState(required(body,"phone"),action);
                r.setStatus(204);
            }
            case APPLICATIONS -> {
                requireSameSite(q);
                if ("GET".equals(method)) {
                    require(q,"admin"); json(r,200,data.applications());
                } else {
                    require(q,"user");
                    long application=data.applyMerchant(sessionValue(q,"phone"));
                    created(r,path+"/me",Map.of("id",application,"status","pending"));
                }
            }
            case APPLICATION_SELF -> {
                requireSameSite(q); require(q,"user","merchant");
                json(r,200,data.applicationStatus(sessionValue(q,"phone"),role(q)));
            }
            case APPLICATION_REVIEW -> {
                requireSameSite(q); require(q,"admin");
                data.reviewMerchant(id,required(body,"status"),uid(q),optional(body,"reason"));
                r.setStatus(204);
            }
            case ADVERTISER_LINK -> {
                requireSameSite(q); require(q,"merchant");
                linkAdvertiser(q,r,body);
            }
            case ADVERTISER_AUTH -> {
                // Only the advertising service may verify a linked shop identity.
                String key=q.getHeader("X-Key");
                if (q.getHeader("Origin")!=null || !"platform".equals(q.getHeader("X-Site")) ||
                        internalKey==null || internalKey.isBlank() || key==null ||
                        !java.security.MessageDigest.isEqual(internalKey.getBytes(StandardCharsets.UTF_8),key.getBytes(StandardCharsets.UTF_8)) ||
                        !data.enabledMerchant(decodeShopAccount(q))) throw new SecurityException("商城商家未启用或请求未授权");
                r.setStatus(204);
            }
            case CATALOG -> {
                if ("GET".equals(method)) {
                    json(r, 200, data.listContent(managementOwner(q)));
                } else {
                    requireContentEditor(q);
                    long createdId = data.addContent(uid(q), required(body, "title"), required(body, "category"),
                            optional(body, "body"), optional(body, "price"), optional(body, "picture"));
                    created(r, path + "/" + createdId, Map.of("id", createdId));
                }
            }
            case ITEM -> {
                if ("GET".equals(method)) {
                    json(r, 200, existing(data.findContent(id, managementOwner(q))));
                    return;
                }
                requireContentEditor(q);
                String owner = uid(q);
                existing(data.findContent(id, owner));
                if ("DELETE".equals(method)) {
                    if (!data.deleteContent(id, owner)) throw notFound();
                } else {
                    if (!data.editContent(id, owner, text(body, "title"), text(body, "category"), text(body, "body"),
                            flag(body, "active"), optional(body, "price"), optional(body, "picture"),
                            "1".equals(flag(body, "removeImage")))) throw notFound();
                }
                r.setStatus(204);
            }
            case IMAGE -> {
                byte[] image = data.findProductImage(id, managementOwner(q));
                if (image == null) throw notFound();
                r.setHeader("X-Content-Type-Options", "nosniff");
                r.setContentType("image/jpeg");
                r.getOutputStream().write(image);
            }
            default -> throw notFound();
        }
    }


    private static final class RelayClient {
        private static final HttpClient INSTANCE = HttpClient.newHttpClient();
    }

    private void linkAdvertiser(HttpServletRequest q,HttpServletResponse r,JsonObject body) throws Exception {
        var payload=new JsonObject();
        payload.addProperty("username",required(body,"username"));
        payload.addProperty("password",required(body,"password"));
        var request=HttpRequest.newBuilder(URI.create(System.getenv("PLATFORM_INTERNAL")+"/api/shop-advertisers"))
                .timeout(java.time.Duration.ofSeconds(8)).header("Content-Type","application/json")
                .header("X-Key",internalKey).header("X-Site",site)
                .header("X-Shop-Account",java.net.URLEncoder.encode(uid(q),StandardCharsets.UTF_8)).header("X-Phone",sessionValue(q,"phone"))
                .POST(HttpRequest.BodyPublishers.ofString(GSON.toJson(payload))).build();
        var response=RelayClient.INSTANCE.send(request,HttpResponse.BodyHandlers.ofString());
        r.setStatus(response.statusCode());
        if(response.statusCode()!=204) {
            r.setContentType("application/json;charset=UTF-8"); r.getWriter().print(response.body());
        }
    }

    private void forward(Resource resource, HttpServletRequest q, HttpServletResponse r,
                         String path, JsonObject body, SiteService data) throws Exception {
        requireSameSite(q);
        String phone = sessionValue(q, "phone");
        if (phone.isEmpty()) throw new SecurityException("尚未登录");
        if (resource == Resource.ADS) require(q, "merchant");
        else require(q,"user","merchant");
        String requestedProduct = required(body, "product");
        if (!requestedProduct.matches("[0-9]+")) throw notFound();
        var product = existing(data.findContent(requestedProduct, resource == Resource.ADS ? uid(q) : null));
        if (!(product.get("active") instanceof Number status) || status.intValue() != 1) throw notFound();
        var payload = new JsonObject();
        payload.addProperty("product", product.get("id").toString());
        payload.addProperty("category", product.get("category").toString());
        if (resource == Resource.ADS) {
            payload.addProperty("title", required(body, "title"));
            payload.addProperty("budget", required(body, "budget"));
            payload.addProperty("landing", publicUrl + "/?product=" + product.get("id"));
        }
        var request = HttpRequest.newBuilder(URI.create(System.getenv("PLATFORM_INTERNAL") + "/api" + path))
                .header("X-Key", internalKey)
                .header("X-Site", site);
        if (resource == Resource.ADS) request.header("X-Shop-Account", java.net.URLEncoder.encode(uid(q),StandardCharsets.UTF_8));
        else request.header("X-Phone", phone);
        if ("GET".equals(q.getMethod())) request.GET();
        else request.header("Content-Type", "application/json")
                .method(q.getMethod(), HttpRequest.BodyPublishers.ofString(GSON.toJson(payload)));
        var response = RelayClient.INSTANCE.send(request.build(), HttpResponse.BodyHandlers.ofString());
        r.setStatus(response.statusCode());
        response.headers().firstValue("Location").ifPresent(location ->
                r.setHeader("Location", resource == Resource.ADS ? platform + location : location));
        if (response.statusCode() != 204) {
            r.setContentType("application/json;charset=UTF-8");
            r.getWriter().print(response.body());
        }
    }

    private Map<String, Object> session(HttpServletRequest q) {
        return Map.of("site", site, "platform", Objects.toString(platform, ""),
                "shop", Objects.toString(System.getenv("SHOP_URL"), ""),
                "user", uid(q), "role", role(q));
    }

    private void requireSameSite(HttpServletRequest q) {
        String origin = q.getHeader("Origin");
        if (origin != null && !origin.equals(publicUrl)) throw new SecurityException("请在本站完成操作");
    }

    private void requireContentEditor(HttpServletRequest q) {
        requireSameSite(q);
        require(q, "merchant");
    }

    private String managementOwner(HttpServletRequest q) {
        if (!"1".equals(q.getParameter("manage"))) return null;
        requireContentEditor(q);
        return uid(q);
    }

    private static void require(HttpServletRequest q, String... roles) {
        if (!Arrays.asList(roles).contains(role(q))) throw new SecurityException("请使用对应角色登录");
    }

    private static String sessionValue(HttpServletRequest q, String key) {
        var current = q.getSession(false);
        return current == null ? "" : Objects.toString(current.getAttribute(key), "");
    }

    private static String uid(HttpServletRequest q) { return sessionValue(q, "uid"); }
    private static String role(HttpServletRequest q) { return sessionValue(q, "role"); }

    private static void refreshSession(HttpServletRequest q, SiteService data) throws Exception {
        String username = uid(q);
        if (!username.isEmpty() && !data.isCurrentAccount(username, sessionValue(q, "phone"), role(q),sessionValue(q,"version"))) {
            var session = q.getSession(false);
            if (session != null) session.invalidate();
        }
    }

    private static JsonObject input(HttpServletRequest q) throws IOException {
        byte[] bytes = q.getInputStream().readNBytes(MAX_BODY + 1);
        if (bytes.length == 0) return new JsonObject();
        if (bytes.length > MAX_BODY) throw new ApiError(413, "请求内容过大");
        String type = Objects.toString(q.getContentType(), "").split(";", 2)[0].strip();
        if (!"application/json".equalsIgnoreCase(type)) throw new ApiError(415, "请发送 application/json");
        var parsed = JsonParser.parseString(new String(bytes, StandardCharsets.UTF_8));
        if (!parsed.isJsonObject()) throw new JsonParseException("Expected a JSON object");
        return parsed.getAsJsonObject();
    }

    private static String decodeShopAccount(HttpServletRequest q) {
        return java.net.URLDecoder.decode(Objects.toString(q.getHeader("X-Shop-Account"),""),StandardCharsets.UTF_8);
    }

    private static String text(JsonObject body, String name) {
        var value = body.get(name);
        if (value == null || value.isJsonNull()) return null;
        if (!value.isJsonPrimitive()) throw new IllegalArgumentException("字段格式有误：" + name);
        return value.getAsString();
    }

    private static String required(JsonObject body, String name) {
        return requiredValue(text(body, name), name);
    }

    private static String requiredValue(String value, String name) {
        if (value == null || value.isBlank()) throw new IllegalArgumentException("缺少字段：" + name);
        return value;
    }

    private static String optional(JsonObject body, String name) {
        return Objects.toString(text(body, name), "");
    }

    private static String flag(JsonObject body, String name) {
        String value = text(body, name);
        if (value == null) return null;
        return switch (value) {
            case "1", "true" -> "1";
            case "0", "false" -> "0";
            default -> throw new IllegalArgumentException("字段必须为布尔值：" + name);
        };
    }

    private static String segment(String path, int index) {
        String[] parts = path.split("/");
        return index < parts.length ? parts[index] : "";
    }

    private static Map<String, Object> existing(Map<String, Object> item) {
        if (item == null) throw notFound();
        return item;
    }

    private static void json(HttpServletResponse r, int status, Object body) throws IOException {
        r.setStatus(status);
        r.setContentType("application/json;charset=UTF-8");
        r.getWriter().print(GSON.toJson(body));
    }

    private static void created(HttpServletResponse r, String path, Object body) throws IOException {
        r.setHeader("Location", "/api" + path);
        json(r, 201, body);
    }

    private static ApiError notFound() { return new ApiError(404, "资源不存在"); }

    private static final class ApiError extends RuntimeException {
        private final int status;

        private ApiError(int status, String message) {
            super(message);
            this.status = status;
        }
    }
}
