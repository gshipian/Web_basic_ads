import java.sql.*;

/** Uses the real demo database accounts; no mocking or cross-site credentials. */
public class DatabaseIsolationCheck {
    public static void main(String[] args) throws Exception {
        for (String site : new String[]{"shop", "platform", "news", "feed"}) {
            String url = "jdbc:mysql://127.0.0.1:33317/" + site
                    + "?allowPublicKeyRetrieval=true&useSSL=false";
            try (Connection c = DriverManager.getConnection(url, site, "demo-local-password")) {
                try (Statement st = c.createStatement(); ResultSet rs = st.executeQuery("SELECT COUNT(*) FROM content")) {
                    if (!rs.next() || rs.getInt(1) < 3) throw new AssertionError(site + " content missing");
                }
                String other = site.equals("platform") ? "shop.content" : "platform.users";
                boolean denied = false;
                try (Statement st = c.createStatement()) {
                    st.executeQuery("SELECT * FROM " + other);
                } catch (SQLException expected) {
                    if (expected.getErrorCode() != 1142 && expected.getErrorCode() != 1044) throw expected;
                    denied = true;
                }
                if (!denied) throw new AssertionError(site + " can read another site's database");
                System.out.println("PASS " + site + ": own database accessible, cross-database query denied");
            }
        }
    }
}
