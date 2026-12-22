package demo.filter;

import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;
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
import java.nio.charset.StandardCharsets;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import java.util.logging.Level;
import java.util.logging.Logger;
import java.util.regex.Pattern;

@WebFilter("/*")
public final class RequestLoggingFilter implements Filter {
    private static final int MAX_EVENT_BYTES = 256;
    private static final Pattern PATH_PARAMETERS = Pattern.compile(";[^/]*");
    private static final Pattern CONTROL_OR_WHITESPACE = Pattern.compile("[\\p{C}\\p{Z}]");
    private static final Pattern NUMERIC_ID = Pattern.compile("[1-9][0-9]{0,9}");
    private static final Set<String> EVENT_TYPES = Set.of(
            "view", "click", "submit", "change", "confirm", "cancel", "scroll");
    private static final Set<String> EVENT_TARGETS = Set.of(
            "home", "button", "link", "form", "category-digital", "category-sport", "category-food",
            "category-clothing", "category-home",
            "tab-overview", "tab-ads", "tab-slots", "tab-stats", "tab-members", "tab-profiles",
            "login", "register", "logout", "search", "clear-search", "explore", "read-latest", "refresh",
            "manage", "create-ad", "open-product-editor", "new-content", "new-ad", "add-member",
            "ad-details", "toggle-member", "clear-profile", "toggle-preview", "clear-draft",
            "reveal-password", "budget-preset", "form-back", "form-cancel", "form-alternate", "dialog", "page",
            "form-login", "form-register", "form-create-content", "form-edit-content", "form-promote-product",
            "form-create-ad", "form-edit-ad", "form-review-ad", "form-edit-slot", "form-add-member");
    private static final Set<String> RESOURCE_TARGETS = Set.of(
            "product-details", "read-content", "ranking-content", "edit-content", "delete-content",
            "review-ad", "toggle-ad", "edit-ad", "edit-slot");

    private final String site = System.getenv().getOrDefault("SITE", "unknown");
    private final String publicUrl = System.getenv().getOrDefault("PUBLIC_URL", "");
    private final Logger logger = Logger.getLogger(RequestLoggingFilter.class.getName() + "." + site);

    @Override
    public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
            throws IOException, ServletException {
        HttpServletRequest httpRequest = (HttpServletRequest) request;
        HttpServletResponse httpResponse = (HttpServletResponse) response;
        long start = System.nanoTime();
        boolean completed = false;
        try {
            if (httpRequest.getRequestURI().equals(httpRequest.getContextPath() + "/api/ui-events")) {
                logUiEvent(httpRequest, httpResponse);
            } else {
                chain.doFilter(request, response);
            }
            completed = true;
        } finally {
            // Tomcat handles an uncaught exception after the filter returns.
            int status = !completed && !httpResponse.isCommitted()
                    ? HttpServletResponse.SC_INTERNAL_SERVER_ERROR
                    : httpResponse.getStatus();
            Level level = completed && status < HttpServletResponse.SC_INTERNAL_SERVER_ERROR
                    ? Level.INFO
                    : Level.WARNING;
            long durationMs = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start);
            logger.log(level, () -> "HTTP site=" + site
                    + " method=" + httpRequest.getMethod()
                    + " path=" + logPath(httpRequest.getRequestURI())
                    + " status=" + status
                    + " duration_ms=" + durationMs);
        }
    }

    private void logUiEvent(HttpServletRequest request, HttpServletResponse response) throws IOException {
        if (!"POST".equals(request.getMethod())) {
            response.setHeader("Allow", "POST");
            response.setStatus(HttpServletResponse.SC_METHOD_NOT_ALLOWED);
            return;
        }
        if (publicUrl.isEmpty() || !publicUrl.equals(request.getHeader("Origin"))) {
            response.setStatus(HttpServletResponse.SC_FORBIDDEN);
            return;
        }
        var session = request.getSession(false);
        if (session == null || session.getAttribute("uid") == null) {
            response.setStatus(HttpServletResponse.SC_FORBIDDEN);
            return;
        }
        try (var data = new SiteService()) {
            if (!data.isCurrentAccount(Objects.toString(session.getAttribute("uid"), ""),
                    Objects.toString(session.getAttribute("phone"), ""), Objects.toString(session.getAttribute("role"), ""),
                    Objects.toString(session.getAttribute("version"), ""))) {
                response.setStatus(HttpServletResponse.SC_FORBIDDEN);
                return;
            }
        } catch (IllegalStateException expiredSession) {
            response.setStatus(HttpServletResponse.SC_FORBIDDEN);
            return;
        } catch (Exception unavailable) {
            logger.log(Level.WARNING, "Could not verify the UI event account", unavailable);
            response.setStatus(HttpServletResponse.SC_SERVICE_UNAVAILABLE);
            return;
        }
        String mediaType = Objects.toString(request.getContentType(), "").split(";", 2)[0].trim();
        if (!"application/json".equalsIgnoreCase(mediaType)) {
            response.setStatus(HttpServletResponse.SC_UNSUPPORTED_MEDIA_TYPE);
            return;
        }
        if (request.getContentLengthLong() > MAX_EVENT_BYTES) {
            response.setStatus(HttpServletResponse.SC_REQUEST_ENTITY_TOO_LARGE);
            return;
        }
        byte[] body = request.getInputStream().readNBytes(MAX_EVENT_BYTES + 1);
        if (body.length > MAX_EVENT_BYTES) {
            response.setStatus(HttpServletResponse.SC_REQUEST_ENTITY_TOO_LARGE);
            return;
        }

        try {
            JsonObject event = JsonParser.parseString(new String(body, StandardCharsets.UTF_8)).getAsJsonObject();
            String type = text(event, "type");
            String target = text(event, "target");
            boolean hasResourceId = RESOURCE_TARGETS.contains(target);
            String id = text(event, "id");
            if (!EVENT_TYPES.contains(type)
                    || (hasResourceId ? !NUMERIC_ID.matcher(id).matches() : !EVENT_TARGETS.contains(target))
                    || event.size() != (hasResourceId ? 3 : 2)) {
                response.setStatus(HttpServletResponse.SC_BAD_REQUEST);
                return;
            }
            logger.info(() -> "UI site=" + site + " type=" + type + " target=" + target
                    + (hasResourceId ? " id=" + id : ""));
            response.setStatus(HttpServletResponse.SC_NO_CONTENT);
        } catch (JsonParseException | IllegalStateException malformed) {
            response.setStatus(HttpServletResponse.SC_BAD_REQUEST);
        }
    }

    private static String text(JsonObject object, String key) {
        var value = object.get(key);
        return value != null && value.isJsonPrimitive() && value.getAsJsonPrimitive().isString()
                ? value.getAsString() : "";
    }

    private static String logPath(String requestUri) {
        // The URI excludes the query string. Strip path parameters such as jsessionid too.
        String path = PATH_PARAMETERS.matcher(requestUri).replaceAll("");
        return CONTROL_OR_WHITESPACE.matcher(path).replaceAll("_");
    }
}
