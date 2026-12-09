package demo.controller;

import com.google.gson.Gson;
import demo.service.SiteService;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.util.*;

@WebServlet("/api/*")
public class Api extends HttpServlet {
    private final Gson gson = new Gson();
    private final String site = System.getenv("SITE");
    private final String platform = System.getenv("PLATFORM_URL");
    private final String internalKey = System.getenv("INTERNAL_KEY");

    private static final Set<String> GET_PATHS = Set.of(
            "/config", "/content", "/product-image", "/ad", "/ads",
            "/stats", "/profiles", "/members", "/slots");

    @Override
    public void doGet(HttpServletRequest q, HttpServletResponse r) { handle(q, r); }

    @Override
    public void doPost(HttpServletRequest q, HttpServletResponse r) { handle(q, r); }

    private void handle(HttpServletRequest q, HttpServletResponse r) {
        try {
            q.setCharacterEncoding("UTF-8");
            r.setContentType("application/json;charset=UTF-8");
            var origins = Arrays.asList(System.getenv("ALLOWED_ORIGINS").split(","));
            String origin = q.getHeader("Origin");
            if (origin != null) {
                if (!origins.contains(origin)) throw new SecurityException("来源未授权");
                r.setHeader("Access-Control-Allow-Origin", origin);
                r.setHeader("Access-Control-Allow-Credentials", "true");
                r.setHeader("Vary", "Origin");
            }

            String path = Objects.toString(q.getPathInfo(), "");
            if (!q.getMethod().equals("POST") && !GET_PATHS.contains(path)) {
                throw new SecurityException("需要POST请求");
            }
            Object result = Map.of("ok", true);
            if (path.equals("/config")) {
                result = Map.of("site", site, "platform", platform, "user", uid(q), "role", role(q));
            } else if (path.equals("/product-image") && q.getMethod().equals("GET")) {
                try (var service = new SiteService()) {
                    var image = service.findProductImage(arg(q, "id"));
                    if (image == null) {
                        r.setStatus(HttpServletResponse.SC_NOT_FOUND);
                    } else {
                        r.setContentType("image/jpeg");
                        r.setHeader("X-Content-Type-Options", "nosniff");
                        r.setHeader("Cache-Control", "no-store");
                        r.getOutputStream().write(image);
                    }
                }
                return;
            } else if (path.equals("/logout")) {
                q.getSession().invalidate();
            } else if (!site.equals("platform") && path.equals("/relay")) {
                relay(q, r);
                return;
            } else {
                try (var service = new SiteService()) {
                    result = dispatch(q, r, path, service);
                }
            }
            r.getWriter().print(gson.toJson(result));
        } catch (Exception e) {
            r.setStatus(e instanceof SecurityException ? 403 : 400);
            try {
                r.getWriter().print(gson.toJson(Map.of("error", Objects.toString(e.getMessage(), "请求失败"))));
            } catch (Exception ignored) {}
        }
    }

    private Object dispatch(HttpServletRequest q, HttpServletResponse r, String path,
                            SiteService service) throws Exception {
        switch (path) {
            case "/register":
                requireSameSite(q);
                service.register(arg(q, "username"), arg(q, "password"), arg(q, "phone"));
                break;
            case "/login":
                requireSameSite(q);
                saveSession(q, service.login(arg(q, "username"), arg(q, "password")));
                break;
            case "/content": return service.listContent();
            case "/content-edit":
                requireContentEditor(q);
                service.editContent(arg(q, "id"), arg(q, "title"), arg(q, "category"),
                        arg(q, "body"), arg(q, "active"), arg(q, "price"), arg(q, "picture"),
                        arg(q, "removeImage").equals("1"));
                break;
            case "/content-delete":
                requireContentEditor(q);
                service.deleteContent(arg(q, "id"));
                break;
            case "/content-save":
                requireContentEditor(q);
                service.addContent(arg(q, "title"), arg(q, "category"), arg(q, "body"),
                        arg(q, "price"), arg(q, "picture"));
                break;
            default:
                if (!site.equals("platform")) throw new IllegalArgumentException("未知接口");
                return dispatchPlatform(q, r, path, service);
        }
        return Map.of("ok", true);
    }

    private Object dispatchPlatform(HttpServletRequest q, HttpServletResponse r, String path,
                                    SiteService service) throws Exception {
        String phone = platformPhone(q, path);
        switch (path) {
            case "/browse":
                service.recordBrowse(adIdentity(q, r, phone), arg(q, "product"), arg(q, "category"));
                break;
            case "/ad":
                return service.selectAd(adIdentity(q, r, phone), arg(q, "site"));
            case "/event":
                service.recordAdEvent(arg(q, "id"), arg(q, "type"));
                break;
            case "/ads":
                require(q, "admin", "merchant");
                return service.listAds(uid(q), role(q));
            case "/submit":
                service.submitAd(phone, arg(q, "title"), arg(q, "category"),
                        arg(q, "product"), arg(q, "landing"), arg(q, "budget"));
                break;
            case "/review":
                require(q, "admin");
                service.reviewAd(arg(q, "id"), arg(q, "approved"), arg(q, "reason"));
                break;
            case "/toggle":
                require(q, "merchant", "admin");
                service.toggleAd(arg(q, "id"), arg(q, "active"), uid(q), role(q));
                break;
            case "/ad-edit":
                require(q, "merchant");
                service.editAd(arg(q, "id"), uid(q), arg(q, "title"), arg(q, "category"),
                        arg(q, "product"), arg(q, "landing"), arg(q, "starts"), arg(q, "ends"));
                break;
            case "/slots":
                require(q, "admin", "publisher");
                return service.listSlots(uid(q), role(q));
            case "/slot-save":
                require(q, "admin", "publisher");
                service.saveSlot(role(q).equals("admin") ? arg(q, "site") : uid(q),
                        arg(q, "name"), arg(q, "active"));
                break;
            case "/member-add":
                require(q, "admin");
                service.addMember(arg(q, "username"), arg(q, "password"), arg(q, "phone"), arg(q, "role"));
                break;
            case "/profiles":
                require(q, "admin");
                return service.listProfiles();
            case "/clear":
                require(q, "admin");
                service.clearProfile(arg(q, "who"));
                break;
            case "/members":
                require(q, "admin");
                return service.listMembers();
            case "/member-toggle":
                require(q, "admin");
                service.toggleMember(arg(q, "username"), arg(q, "enabled"));
                break;
            case "/stats":
                require(q, "admin", "merchant", "publisher");
                return service.stats(uid(q), role(q));
            default:
                throw new IllegalArgumentException("未知接口");
        }
        return Map.of("ok", true);
    }

    private void requireSameSite(HttpServletRequest q) {
        String origin = q.getHeader("Origin");
        if (origin != null && !origin.equals(System.getenv("PUBLIC_URL"))) {
            throw new SecurityException("请在本站完成注册或登录");
        }
    }

    private String platformPhone(HttpServletRequest q, String path) {
        String source = q.getHeader("X-Site");
        String forwardedPhone = q.getHeader("X-Phone");
        if (source != null || forwardedPhone != null || q.getHeader("X-Key") != null) {
            if (internalKey == null || internalKey.isBlank()
                    || !Objects.equals(q.getHeader("X-Key"), internalKey)
                    || !allowedRelay(source, path.substring(1))) {
                throw new SecurityException("无效的站间请求");
            }
            if ("/ad".equals(path) && !source.equals(arg(q, "site"))) {
                throw new SecurityException("广告位必须属于请求站点");
            }
            return SiteService.normalizePhone(Objects.toString(forwardedPhone, ""));
        }
        return arg(q, "anonymous").equals("1") ? "" : sessionPhone(q);
    }

    private String adIdentity(HttpServletRequest q, HttpServletResponse r, String phone) throws Exception {
        return phone.isEmpty() ? guest(q, r) : SiteService.phoneIdentity(phone, internalKey);
    }

    private static boolean allowedRelay(String site, String action) {
        return ("shop".equals(site) && List.of("browse", "submit").contains(action))
                || (("news".equals(site) || "feed".equals(site)) && List.of("ad", "event").contains(action));
    }

    private void relay(HttpServletRequest q, HttpServletResponse r) throws Exception {
        String phone = sessionPhone(q);
        if (phone.isEmpty()) throw new SecurityException("尚未登录");
        String action = arg(q, "action");
        if (!allowedRelay(site, action)) throw new SecurityException("接口不允许转发");
        if (action.equals("submit")) require(q, "merchant");
        var form = new StringJoiner("&");
        q.getParameterMap().forEach((key, values) -> {
            if (!List.of("action", "phone", "site").contains(key)) {
                form.add(encode(key) + "=" + encode(values[0]));
            }
        });
        if (action.equals("ad")) form.add("site=" + encode(site));
        var request = HttpRequest.newBuilder(URI.create(System.getenv("PLATFORM_INTERNAL") + "/api/" + action))
                .header("X-Key", internalKey)
                .header("X-Site", site)
                .header("X-Phone", phone)
                .header("Content-Type", "application/x-www-form-urlencoded")
                .POST(HttpRequest.BodyPublishers.ofString(form.toString())).build();
        var response = HttpClient.newHttpClient().send(request, HttpResponse.BodyHandlers.ofString());
        r.setStatus(response.statusCode());
        r.getWriter().print(response.body());
    }

    private static String guest(HttpServletRequest q, HttpServletResponse r) {
        String visitor = "";
        if (q.getCookies() != null) {
            for (var cookie : q.getCookies()) {
                if (cookie.getName().equals("visitor")) visitor = cookie.getValue();
            }
        }
        if (!visitor.matches("[a-f0-9-]{36}")) {
            visitor = UUID.randomUUID().toString();
            r.addHeader("Set-Cookie", "visitor=" + visitor + "; Path=/; Max-Age=2592000; Secure; HttpOnly; SameSite=None");
        }
        return "v:" + visitor;
    }

    private void requireContentEditor(HttpServletRequest q) {
        require(q, site.equals("shop") ? "merchant" : "publisher");
        if (role(q).equals("publisher") && !uid(q).equals(site)) {
            throw new SecurityException("不能管理其他媒体");
        }
    }

    private static void require(HttpServletRequest q, String... roles) {
        if (!Arrays.asList(roles).contains(role(q))) throw new SecurityException("请使用对应角色登录");
    }

    private static void saveSession(HttpServletRequest q, Map<String, Object> account) {
        var session = q.getSession();
        q.changeSessionId();
        session.setAttribute("uid", account.get("username"));
        session.setAttribute("role", account.get("role"));
        session.setAttribute("phone", account.get("phone"));
    }

    private static String sessionPhone(HttpServletRequest q) {
        var session = q.getSession(false);
        return session == null ? "" : Objects.toString(session.getAttribute("phone"), "");
    }

    private static String arg(HttpServletRequest q, String key) {
        return Objects.toString(q.getParameter(key), "");
    }

    private static String uid(HttpServletRequest q) {
        return sessionPhone(q).isEmpty() ? "" : Objects.toString(q.getSession().getAttribute("uid"), "");
    }

    private static String role(HttpServletRequest q) {
        return sessionPhone(q).isEmpty() ? "" : Objects.toString(q.getSession().getAttribute("role"), "");
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8);
    }
}
