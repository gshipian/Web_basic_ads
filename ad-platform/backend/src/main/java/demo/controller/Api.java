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
        ACCOUNTS("/accounts", "POST"),
        CATALOG("/content", "GET"),
        ITEM("/content/\\d+", "GET"),

        BROWSING("/browsing-events", "POST"),
        DELIVERIES("/ad-deliveries", "POST"),
        DELIVERY("/ad-deliveries/[0-9a-fA-F-]{36}", "GET"),
        DELIVERY_EVENT("/ad-deliveries/[0-9a-fA-F-]{36}/(impression|click)", "PUT"),
        ADS("/ads", "GET, POST"),
        AD("/ads/\\d+", "GET, PATCH"),
        AD_APPROVAL("/ads/\\d+/approval", "PUT"),
        AD_STATUS("/ads/\\d+/status", "PUT"),
        SLOTS("/slots", "GET"),
        SLOT("/slots/[A-Za-z0-9-]+", "PUT"),
        MEMBERS("/members", "GET, POST, PATCH"),
        PROFILES("/profiles", "GET, DELETE"),
        STATS("/stats", "GET");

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
                dispatchLocal(resource, q, r, path, method, body, data);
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
                var current = q.getSession();
                q.changeSessionId();
                current.setAttribute("uid", account.get("username"));
                current.setAttribute("role", account.get("role"));
                current.setAttribute("phone", account.get("phone"));
                created(r, path, session(q));
            }
            case ACCOUNTS -> {
                requireSameSite(q);
                data.register(required(body, "username"), required(body, "password"), required(body, "phone"));
                json(r, 201, Map.of("ok", true));
            }
            case CATALOG -> {
                if ("GET".equals(method)) {
                    json(r, 200, data.listContent());
                } else {
                    requireContentEditor(q);
                    long createdId = data.addContent(required(body, "title"), required(body, "category"), optional(body, "body"));
                    created(r, path + "/" + createdId, Map.of("id", createdId));
                }
            }
            case ITEM -> {
                if ("GET".equals(method)) {
                    json(r, 200, existing(data.findContent(id)));
                    return;
                }
                requireContentEditor(q);
                if ("DELETE".equals(method)) {
                    data.deleteContent(id);
                } else {
                    existing(data.findContent(id));
                    data.editContent(id, text(body, "title"), text(body, "category"), text(body, "body"), flag(body, "active"));
                }
                r.setStatus(204);
            }

            case BROWSING, DELIVERIES, DELIVERY, DELIVERY_EVENT, ADS, AD, AD_APPROVAL, AD_STATUS, SLOTS, SLOT, MEMBERS, PROFILES, STATS ->
                    platform(resource, q, r, path, method, body, data);
        }
    }


    private void platform(Resource resource, HttpServletRequest q, HttpServletResponse r, String path,
                          String method, JsonObject body, SiteService data) throws Exception {
        String id = segment(path, 2);
        String source = forwardedSite(q, resource);
        switch (resource) {
            case BROWSING -> {
                long event = data.recordBrowse(identity(q, r, source), required(body, "product"), required(body, "category"));
                json(r, 201, Map.of("id", event));
            }
            case DELIVERIES -> {
                String targetSite = source == null ? required(body, "site") : source;
                if (source != null && body.has("site") && !source.equals(text(body, "site"))) {
                    throw new SecurityException("广告位必须属于请求站点");
                }
                var delivery = data.selectAd(identity(q, r, source), targetSite);
                if (delivery.containsKey("delivery")) created(r, path + "/" + delivery.get("delivery"), delivery);
                else r.setStatus(204);
            }
            case DELIVERY -> {
                var delivery = existing(data.findDelivery(id, identity(q, r, source)));
                if (source != null && !source.equals(delivery.get("site"))) throw notFound();
                json(r, 200, delivery);
            }
            case DELIVERY_EVENT -> {
                if (source != null) {
                    var delivery = existing(data.findDelivery(id, identity(q, r, source)));
                    if (!source.equals(delivery.get("site"))) throw notFound();
                }
                data.recordAdEvent(id, path.endsWith("/click") ? "click" : "view");
                r.setStatus(204);
            }
            case ADS -> {
                if ("GET".equals(method)) {
                    require(q, "admin", "merchant");
                    json(r, 200, data.listAds(uid(q), role(q)));
                } else {
                    String phone = phone(q, source);
                    long ad = data.submitAd(phone, required(body, "title"), required(body, "category"),
                            required(body, "product"), required(body, "landing"), required(body, "budget"));
                    created(r, path + "/" + ad, Map.of("id", ad));
                }
            }
            case AD -> {
                require(q, "admin", "merchant");
                if ("GET".equals(method)) {
                    json(r, 200, existing(data.findAd(id, uid(q), role(q))));
                } else {
                    require(q, "merchant");
                    existing(data.findAd(id, uid(q), role(q)));
                    if (List.of("title", "category", "product", "landing", "starts", "ends")
                            .stream().allMatch(field -> text(body, field) == null)) {
                        throw new IllegalArgumentException("请提供要修改的广告字段");
                    }
                    data.editAd(id, uid(q), text(body, "title"), text(body, "category"), text(body, "product"),
                            text(body, "landing"), text(body, "starts"), text(body, "ends"));
                    r.setStatus(204);
                }
            }
            case AD_APPROVAL -> {
                require(q, "admin");
                existing(data.findAd(id, uid(q), role(q)));
                String status = required(body, "approved");
                if (!List.of("-1", "0", "1").contains(status)) throw new IllegalArgumentException("无效的审核状态");
                data.reviewAd(id, status, optional(body, "reason"));
                r.setStatus(204);
            }
            case AD_STATUS -> {
                require(q, "admin", "merchant");
                existing(data.findAd(id, uid(q), role(q)));
                data.toggleAd(id, requiredValue(flag(body, "active"), "active"), uid(q), role(q));
                r.setStatus(204);
            }
            case SLOTS -> {
                require(q, "admin", "publisher");
                json(r, 200, data.listSlots(uid(q), role(q)));
            }
            case SLOT -> {
                require(q, "admin", "publisher");
                if ("publisher".equals(role(q)) && !uid(q).equals(id)) {
                    throw new SecurityException("只能修改本站广告位");
                }
                data.saveSlot(id, required(body, "name"), requiredValue(flag(body, "active"), "active"));
                r.setStatus(204);
            }
            case MEMBERS -> {
                require(q, "admin");
                if ("GET".equals(method)) {
                    json(r, 200, data.listMembers());
                } else if ("POST".equals(method)) {
                    data.addMember(required(body, "username"), required(body, "password"),
                            required(body, "phone"), required(body, "role"));
                    json(r, 201, Map.of("ok", true));
                } else {
                    data.toggleMember(requiredValue(q.getParameter("username"), "username"),
                            requiredValue(flag(body, "enabled"), "enabled"));
                    r.setStatus(204);
                }
            }
            case PROFILES -> {
                require(q, "admin");
                if ("GET".equals(method)) json(r, 200, data.listProfiles());
                else {
                    data.clearProfile(requiredValue(q.getParameter("who"), "who"));
                    r.setStatus(204);
                }
            }
            case STATS -> {
                require(q, "admin", "merchant", "publisher");
                json(r, 200, data.stats(uid(q), role(q)));
            }
            default -> throw notFound();
        }
    }

    private String forwardedSite(HttpServletRequest q, Resource resource) {
        String source = q.getHeader("X-Site");
        String key = q.getHeader("X-Key");
        String forwardedPhone = q.getHeader("X-Phone");
        if (source == null && key == null && forwardedPhone == null) return null;
        boolean shopAction = "shop".equals(source)
                && (resource == Resource.BROWSING || (resource == Resource.ADS && "POST".equals(q.getMethod())));
        boolean mediaAction = ("news".equals(source) || "feed".equals(source))
                && List.of(Resource.DELIVERIES, Resource.DELIVERY, Resource.DELIVERY_EVENT).contains(resource);
        if (internalKey == null || internalKey.isBlank() || !Objects.equals(internalKey, key)
                || !(shopAction || mediaAction)) throw new SecurityException("无效的站间请求");
        return source;
    }

    private static String phone(HttpServletRequest q, String source) {
        if (source != null) return SiteService.normalizePhone(Objects.toString(q.getHeader("X-Phone"), ""));
        return "1".equals(q.getParameter("anonymous")) ? "" : sessionValue(q, "phone");
    }

    private String identity(HttpServletRequest q, HttpServletResponse r, String source) throws Exception {
        String phone = phone(q, source);
        if (!phone.isEmpty()) return SiteService.phoneIdentity(phone, internalKey);
        String visitor = "";
        if (q.getCookies() != null) {
            for (var cookie : q.getCookies()) {
                if ("visitor".equals(cookie.getName())) visitor = cookie.getValue();
            }
        }
        if (!visitor.matches("[a-f0-9-]{36}")) {
            visitor = UUID.randomUUID().toString();
            r.addHeader("Set-Cookie", "visitor=" + visitor + "; Path=/; Max-Age=2592000; Secure; HttpOnly; SameSite=None");
        }
        return "v:" + visitor;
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
        require(q, site.equals("shop") ? "merchant" : "publisher");
        if (role(q).equals("publisher") && !uid(q).equals(site)) {
            throw new SecurityException("不能管理其他媒体");
        }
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
