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
import java.security.MessageDigest;
import java.sql.SQLIntegrityConstraintViolationException;
import java.util.*;
import java.util.regex.Pattern;

@WebServlet("/api/*")
public class Api extends HttpServlet {
    private static final Gson GSON = new Gson();
    private static final int MAX_BODY = 2 * 1024 * 1024;
    private final String site = System.getenv("SITE");
    private final String platform = System.getenv("PLATFORM_URL");
    private static final String internalKey = System.getenv("INTERNAL_KEY");
    private final String identityKey = Objects.toString(System.getenv("AD_IDENTITY_KEY"), internalKey);
    private static final String publicUrl = System.getenv("PUBLIC_URL");
    private static final Set<String> origins = new HashSet<>(Arrays.asList(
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
        STATS("/stats", "GET"),
        ADVERTISER_LINK("/shop-advertisers", "POST"),
        MERCHANT_AUTHORIZATION("/members/merchant-authorization", "PUT");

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

    /** Shared by the authorization filter and the Servlet, including rejection responses. */
    public static void prepareResponse(HttpServletRequest q, HttpServletResponse r) {
        r.setCharacterEncoding(StandardCharsets.UTF_8.name());
        r.setHeader("Cache-Control", "no-store");
        r.setHeader("Vary", "Origin");
        String origin = q.getHeader("Origin");
        if (origin != null) {
            if (!origins.contains(origin)) throw new SecurityException("来源未授权");
            r.setHeader("Access-Control-Allow-Origin", origin);
            r.setHeader("Access-Control-Allow-Credentials", "true");
        }
    }

    /** Uses the Servlet's exact relay-authentication rules; spoofed headers throw. */
    public static boolean authenticatedShopAdRelay(HttpServletRequest q) {
        String source = forwardedSite(q, Resource.ADS);
        if (source == null) requireSameSite(q);
        return "shop".equals(source);
    }

    @Override
    protected void service(HttpServletRequest q, HttpServletResponse r) throws IOException {
        try {
            prepareResponse(q, r);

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
                var previous = q.getSession(false);
                if (previous != null) previous.invalidate();
                var current = q.getSession();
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
                requireSameSite(q);
                require(q, "admin");
                json(r, 200, data.listContent());
            }
            case ITEM -> {
                requireSameSite(q);
                require(q, "admin");
                json(r, 200, existing(data.findContent(id)));
            }

            case BROWSING, DELIVERIES, DELIVERY, DELIVERY_EVENT, ADS, AD, AD_APPROVAL, AD_STATUS, SLOTS, SLOT, MEMBERS, PROFILES, STATS, ADVERTISER_LINK, MERCHANT_AUTHORIZATION ->
                    platform(resource, q, r, path, method, body, data);
        }
    }


    private void platform(Resource resource, HttpServletRequest q, HttpServletResponse r, String path,
                          String method, JsonObject body, SiteService data) throws Exception {
        String id = segment(path, 2);
        String source = forwardedSite(q, resource);
        if (source == null) requireSameSite(q);
        switch (resource) {
            case BROWSING -> {
                long event = data.recordBrowse(relayedIdentity(q, source), required(body, "product"), required(body, "category"));
                json(r, 201, Map.of("id", event));
            }
            case DELIVERIES -> {
                var delivery = data.selectAd(relayedIdentity(q, source), source);
                if (delivery.containsKey("delivery")) created(r, path + "/" + delivery.get("delivery"), delivery);
                else r.setStatus(204);
            }
            case DELIVERY -> {
                var delivery = existing(data.findDelivery(id, relayedIdentity(q, source), source));
                json(r, 200, delivery);
            }
            case DELIVERY_EVENT -> {
                if (!data.recordAdEvent(id, relayedIdentity(q, source), source, path.endsWith("/click") ? "click" : "view")) {
                    throw notFound();
                }
                r.setStatus(204);
            }
            case ADS -> {
                if ("GET".equals(method)) {
                    require(q, "admin", "merchant");
                    json(r, 200, data.listAds(uid(q), role(q)));
                } else {
                    if (source == null) require(q, "merchant");
                    String owner = source == null ? uid(q) : data.linkedAdvertiser(decodeShopAccount(q));
                    long ad = data.submitAd(owner, required(body, "title"), required(body, "category"),
                            required(body, "product"), required(body, "landing"), required(body, "budget"));
                    created(r, path + "/" + ad, Map.of("id", ad));
                }
            }
            case ADVERTISER_LINK -> {
                if (!"shop".equals(source)) throw new SecurityException("请通过商城完成关联");
                data.linkAdvertiser(decodeShopAccount(q),relayedPhone(q),
                        required(body,"username"),required(body,"password"));
                r.setStatus(204);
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
            case MERCHANT_AUTHORIZATION -> {
                // An independent advertising-platform administrator explicitly grants this role.
                require(q,"admin");
                data.authorizeMerchant(required(body,"username"));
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

    private static String forwardedSite(HttpServletRequest q, Resource resource) {
        String source = q.getHeader("X-Site");
        String key = q.getHeader("X-Key");
        String forwardedPhone = q.getHeader("X-Phone");
        String guest = q.getHeader("X-Ad-Guest");
        if (source == null && key == null && forwardedPhone == null && guest == null && q.getHeader("X-Shop-Account") == null) return null;
        boolean shopAction = "shop".equals(source)
                && (resource == Resource.BROWSING || resource == Resource.ADVERTISER_LINK || (resource == Resource.ADS && "POST".equals(q.getMethod())));
        boolean mediaAction = ("news".equals(source) || "feed".equals(source))
                && List.of(Resource.DELIVERIES, Resource.DELIVERY, Resource.DELIVERY_EVENT).contains(resource);
        if (q.getHeader("Origin") != null || internalKey == null || internalKey.isBlank()
                || key == null || !MessageDigest.isEqual(internalKey.getBytes(StandardCharsets.UTF_8), key.getBytes(StandardCharsets.UTF_8))
                || !(shopAction || mediaAction)) throw new SecurityException("无效的站间请求");
        return source;
    }

    private static String relayedPhone(HttpServletRequest q) {
        String phone = q.getHeader("X-Phone");
        if (phone == null || phone.isBlank()) throw new SecurityException("缺少已登录用户的站间身份");
        return SiteService.normalizePhone(phone);
    }

    private String relayedIdentity(HttpServletRequest q, String source) throws Exception {
        if (source == null) throw new SecurityException("请通过商城或媒体站点操作");
        String guest = q.getHeader("X-Ad-Guest");
        if (guest != null) {
            if (!List.of("news", "feed").contains(source) || q.getHeader("X-Phone") != null
                    || !guest.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
                    || "GET".equals(q.getMethod())) throw new SecurityException("无效的匿名广告会话");
            return "guest:" + source + ":" + guest;
        }
        return SiteService.phoneIdentity(relayedPhone(q), identityKey);
    }

    private Map<String, Object> session(HttpServletRequest q) {
        return Map.of("site", site, "platform", Objects.toString(platform, ""),
                "shop", Objects.toString(System.getenv("SHOP_URL"), ""),
                "user", uid(q), "role", role(q));
    }

    private static void requireSameSite(HttpServletRequest q) {
        String origin = q.getHeader("Origin");
        if (origin != null && !origin.equals(publicUrl)) throw new SecurityException("请在本站完成操作");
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
        if (!username.isEmpty() && !data.isCurrentAccount(username, sessionValue(q, "phone"), role(q))) {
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
