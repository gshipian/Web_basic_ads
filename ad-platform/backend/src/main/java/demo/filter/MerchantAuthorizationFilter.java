package demo.filter;

import com.google.gson.Gson;
import demo.controller.Api;
import demo.service.SiteService;
import jakarta.servlet.Filter;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.ServletRequest;
import jakarta.servlet.ServletResponse;
import jakarta.servlet.annotation.WebFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

import java.io.IOException;
import java.util.Map;
import java.util.Objects;
import java.util.logging.Level;
import java.util.logging.Logger;

/** Restricts new advertising applications without changing other resources. */
@WebFilter(servletNames = "demo.controller.Api")
public final class MerchantAuthorizationFilter implements Filter {
    // Servlet-name filters run after URL-pattern filters, so RequestLoggingFilter
    // still records both allowed requests and requests rejected here.
    private static final Gson GSON = new Gson();
    private static final Logger LOGGER = Logger.getLogger(MerchantAuthorizationFilter.class.getName());

    @Override
    public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
            throws IOException, ServletException {
        var q = (HttpServletRequest) request;
        var r = (HttpServletResponse) response;
        if (!"POST".equals(q.getMethod()) || !"/ads".equals(q.getPathInfo())) {
            chain.doFilter(request, response);
            return;
        }

        try {
            Api.prepareResponse(q, r);
            // Only a relay authenticated by the existing shared-key mechanism is exempt
            // from the platform Session check. The Servlet independently authenticates it.
            if (!Api.authenticatedShopAdRelay(q)) {
                var session = q.getSession(false);
                if (session == null) throw new SecurityException("请使用对应角色登录");
                String username;
                String phone;
                String role;
                try {
                    username = Objects.toString(session.getAttribute("uid"), "");
                    phone = Objects.toString(session.getAttribute("phone"), "");
                    role = Objects.toString(session.getAttribute("role"), "");
                } catch (IllegalStateException expiredSession) {
                    throw new SecurityException("请使用对应角色登录");
                }
                if (username.isBlank() || !"merchant".equals(role))
                    throw new SecurityException("请使用对应角色登录");

                try (var data = new SiteService()) {
                    if (!data.isCurrentAccount(username, phone, role)) {
                        // Preserve the original Servlet's expired-account Session invalidation.
                        try { session.invalidate(); } catch (IllegalStateException alreadyExpired) { }
                        throw new SecurityException("需要已启用的平台广告商账号");
                    }
                    data.requireLinkedShopAuthorization(username);
                }
            }
        } catch (SecurityException denied) {
            reject(r, denied.getMessage());
            return;
        } catch (Exception unavailable) {
            LOGGER.log(Level.WARNING, "Could not verify merchant authorization", unavailable);
            reject(r, "暂时无法核验关联商家身份");
            return;
        }
        // No request body is read by this filter. The existing Servlet owns the
        // JSON validation, its own role checks, and the advertisement creation.
        chain.doFilter(request, response);
    }

    private static void reject(HttpServletResponse response, String message) throws IOException {
        response.setStatus(403);
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().print(GSON.toJson(Map.of("error", message)));
    }
}
