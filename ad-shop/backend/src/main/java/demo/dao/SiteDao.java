package demo.dao;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.List;
import java.util.Map;

/** SQL operations for the current site's database connection. */
public final class SiteDao implements AutoCloseable {
    private final Connection connection = Database.open();

    public SiteDao() throws SQLException {}

    @Override
    public void close() throws SQLException { connection.close(); }

    @FunctionalInterface
    public interface Operation<T> { T run() throws Exception; }

    public <T> T inTransaction(Operation<T> operation) throws Exception {
        connection.setAutoCommit(false);
        try {
            T result = operation.run();
            connection.commit();
            return result;
        } catch (Exception error) {
            connection.rollback();
            throw error;
        } finally {
            connection.setAutoCommit(true);
        }
    }

    private static final String PRODUCT_FIELDS =
            "id,title,category,body,active,price_cents,image_jpeg IS NOT NULL AS has_image";

    public List<Map<String, Object>> listContent(String owner) throws Exception {
        return Database.query(connection,
                "SELECT " + PRODUCT_FIELDS + " FROM content WHERE (? IS NULL AND active=1) OR owner=? ORDER BY id",
                owner, owner);
    }

    public byte[] findProductImage(String id, String owner) throws Exception {
        try (var query = connection.prepareStatement(
                "SELECT image_jpeg FROM content WHERE id=? AND ((? IS NULL AND active=1) OR owner=?)")) {
            query.setString(1, id);
            query.setString(2, owner);
            query.setString(3, owner);
            try (var rows = query.executeQuery()) {
                return rows.next() ? rows.getBytes(1) : null;
            }
        }
    }

    public List<Map<String, Object>> findContent(String id, String owner) throws Exception {
        return Database.query(connection, "SELECT " + PRODUCT_FIELDS
                + " FROM content WHERE id=? AND ((? IS NULL AND active=1) OR owner=?)", id, owner, owner);
    }

    public boolean editContent(String id, String owner, String title, String category, String body, String active,
                            Integer priceCents, byte[] image, boolean removeImage) throws Exception {
        return Database.exec(connection,
                """
                UPDATE content SET title=COALESCE(?,title),category=COALESCE(?,category),body=COALESCE(?,body),active=COALESCE(?,active),price_cents=COALESCE(?,price_cents),
                image_jpeg=CASE WHEN ? THEN NULL ELSE COALESCE(?,image_jpeg) END WHERE id=? AND owner=?
                """, title, category, body, active, priceCents, removeImage, image, id, owner) > 0;
    }

    public boolean deleteContent(String id, String owner) throws Exception {
        return Database.exec(connection, "DELETE FROM content WHERE id=? AND owner=?", id, owner) > 0;
    }

    public long addContent(String owner, String title, String category, String body, Integer priceCents, byte[] image) throws Exception {
        return Database.insert(connection,
                "INSERT INTO content(owner,title,category,body,price_cents,image_jpeg) VALUES(?,?,?,?,?,?)",
                owner, title, category, body, priceCents, image);
    }

    public List<Map<String, Object>> findEnabledUser(String username) throws Exception {
        return Database.query(connection,
                "SELECT phone,username,password_hash,role FROM users WHERE username=? AND enabled=1", username);
    }

    public boolean isEnabledAccount(String username, String phone, String role) throws Exception {
        return !Database.query(connection,
                "SELECT 1 FROM users WHERE username=? AND phone=? AND role=? AND enabled=1",
                username, phone, role).isEmpty();
    }

    public long recordBrowse(String who, String product, String category) throws Exception {
        return Database.insert(connection,
                "INSERT INTO events(who,product,category) VALUES(?,?,?)", who, product, category);
    }

    public List<Map<String, Object>> activeSlots(String site) throws Exception {
        return Database.query(connection,
                "SELECT id FROM slots WHERE site=? AND active=1", site);
    }

    public List<Map<String, Object>> listAds(String username, String role) throws Exception {
        return Database.query(connection,
                "SELECT * FROM ads WHERE owner=? OR ?='admin'", username, role);
    }

    public List<Map<String, Object>> findMerchantByPhone(String phone) throws Exception {
        return Database.query(connection,
                "SELECT username FROM users WHERE phone=? AND role='merchant' AND enabled=1", phone);
    }

    public long insertAd(String owner, String title, String category, String product, String landing, int budget) throws Exception {
        return Database.insert(connection,
                "INSERT INTO ads(owner,title,category,product,landing,budget) VALUES(?,?,?,?,?,?)", owner, title, category, product, landing, budget);
    }

    public void reviewAd(String id, String approved, String reason) throws Exception {
        Database.exec(connection,
                "UPDATE ads SET approved=?,reason=? WHERE id=?", approved, reason, id);
    }

    public void toggleAd(String id, String active, String username, String role) throws Exception {
        Database.exec(connection,
                "UPDATE ads SET active=? WHERE id=? AND (owner=? OR ?='admin')", active, id, username, role);
    }

    public void editAd(String id, String owner, String title, String category, String product, String landing, String starts, String ends) throws Exception {
        Database.exec(connection,
                "UPDATE ads SET title=?,category=?,product=?,landing=?,starts=?,ends=?,approved=0 WHERE id=? AND owner=?", title, category, product, landing, starts, ends, id, owner);
    }

    public List<Map<String, Object>> listSlots(String username, String role) throws Exception {
        return Database.query(connection,
                "SELECT * FROM slots WHERE site=? OR ?='admin'", username, role);
    }

    public void saveSlot(String site, String name, String active) throws Exception {
        Database.exec(connection,
                "INSERT INTO slots(site,name,active) VALUES(?,?,?) ON DUPLICATE KEY UPDATE name=VALUES(name),active=VALUES(active)", site, name, active);
    }

    public void insertMember(String phone, String username, String hash, String role) throws Exception {
        Database.exec(connection,
                "INSERT INTO users(phone,username,password_hash,role) VALUES(?,?,?,?)", phone, username, hash, role);
    }

    public List<Map<String, Object>> listProfiles() throws Exception {
        return Database.query(connection,
                "SELECT who,category,COUNT(*) views FROM events GROUP BY who,category");
    }

    public void clearProfile(String who) throws Exception {
        Database.exec(connection,
                "DELETE FROM events WHERE who=?", who);
    }

    public List<Map<String, Object>> listMembers() throws Exception {
        return Database.query(connection,
                "SELECT username,role,enabled FROM users");
    }

    public void toggleMember(String username, String enabled) throws Exception {
        Database.exec(connection,
                "UPDATE users SET enabled=? WHERE username=? AND role<>'admin'", enabled, username);
    }

    public List<Map<String, Object>> stats(String username, String role) throws Exception {
        return Database.query(connection,
                "SELECT a.title,d.site,SUM(d.seen) impressions,SUM(d.clicked) clicks,SUM(d.charge) cents FROM deliveries d JOIN ads a ON a.id=d.ad_id WHERE ?='admin' OR (?='merchant' AND a.owner=?) OR (?='publisher' AND d.site=?) GROUP BY a.title,d.site", role, role, username, role, username);
    }

    public List<Map<String, Object>> eligibleAds() throws Exception {
        return Database.query(connection,
                "SELECT * FROM ads WHERE owner IN (SELECT username FROM users WHERE enabled=1) AND approved=1 AND active=1 AND spent+11<=budget AND starts<=CURRENT_TIMESTAMP AND ends>CURRENT_TIMESTAMP ORDER BY id");
    }

    public List<Map<String, Object>> recentHistory(String who) throws Exception {
        return Database.query(connection,
                "SELECT product,category FROM events WHERE who=? ORDER BY id DESC LIMIT 20", who);
    }

    public void insertDelivery(String id, Object adId, String site, String who, String reason) throws Exception {
        Database.exec(connection,
                "INSERT INTO deliveries(id,ad_id,site,who,reason) VALUES(?,?,?,?,?)", id, adId, site, who, reason);
    }

    public List<Map<String, Object>> lockDelivery(String id) throws Exception {
        return Database.query(connection,
                "SELECT d.*,a.budget,a.spent FROM deliveries d JOIN ads a ON a.id=d.ad_id WHERE d.id=? FOR UPDATE", id);
    }

    public void addSpend(Object adId, int charge) throws Exception {
        Database.exec(connection,
                "UPDATE ads SET spent=spent+? WHERE id=?", charge, adId);
    }

    public void markDelivery(String id, boolean click, int charge) throws Exception {
        String flag = click ? "clicked" : "seen";
        Database.exec(connection, "UPDATE deliveries SET " + flag + "=1,charge=charge+? WHERE id=?", charge, id);
    }
}
