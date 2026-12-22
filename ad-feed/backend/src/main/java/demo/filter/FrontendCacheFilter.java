package demo.filter;

import jakarta.servlet.Filter;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.ServletRequest;
import jakarta.servlet.ServletResponse;
import jakarta.servlet.annotation.WebFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;

/** Revalidate frontend entry points and code on navigation, including after a redeploy. */
@WebFilter("/*")
public final class FrontendCacheFilter implements Filter {
    @Override
    public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
            throws IOException, ServletException {
        var q = (HttpServletRequest) request;
        var r = (HttpServletResponse) response;
        String path = q.getRequestURI().substring(q.getContextPath().length());
        if (path.isEmpty() || path.equals("/") || path.endsWith(".html")
                || path.endsWith(".js") || path.endsWith(".css")) {
            r.setHeader("Cache-Control", "no-cache, max-age=0, must-revalidate");
        }
        chain.doFilter(request, response);
    }
}
