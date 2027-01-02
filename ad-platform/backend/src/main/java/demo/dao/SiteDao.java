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

    public List<Map<String, Object>> listContent() throws Exception {
        return Database.query(connection,
                "SELECT * FROM content ORDER BY id");
    }

    public List<Map<String, Object>> findContent(String id) throws Exception {
        return Database.query(connection, "SELECT * FROM content WHERE id=?", id);
    }

    public void editContent(String id, String title, String category, String body, String active) throws Exception {
        Database.exec(connection,
                "UPDATE content SET title=COALESCE(?,title),category=COALESCE(?,category),body=COALESCE(?,body),active=COALESCE(?,active) WHERE id=?", title, category, body, active, id);
    }

    public void deleteContent(String id) throws Exception {
        Database.exec(connection,
                "DELETE FROM content WHERE id=?", id);
    }

    public long addContent(String title, String category, String body) throws Exception {
        return Database.insert(connection,
                "INSERT INTO content(title,category,body) VALUES(?,?,?)", title, category, body);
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

    public List<Map<String, Object>> findAd(String id, String username, String role) throws Exception {
        return Database.query(connection, "SELECT * FROM ads WHERE id=? AND (owner=? OR ?='admin')",
                id, username, role);
    }

    public List<Map<String, Object>> findLinkedAdvertiser(String shopAccount) throws Exception {
        return Database.query(connection,
                "SELECT platform_user FROM shop_advertisers WHERE shop_user=?", shopAccount);
    }

    public List<Map<String,Object>> findLinkedShop(String platformAccount) throws Exception {
        return Database.query(connection,"SELECT shop_user FROM shop_advertisers WHERE platform_user=?",platformAccount);
    }

    public void insertAdvertiserLink(String shopAccount,String platformAccount) throws Exception {
        Database.exec(connection,"INSERT INTO shop_advertisers(shop_user,platform_user) VALUES(?,?)",shopAccount,platformAccount);
    }

    public boolean isEnabledMerchant(String username) throws Exception {
        return !Database.query(connection,
                "SELECT 1 FROM users WHERE username=? AND role='merchant' AND enabled=1", username).isEmpty();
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
                "UPDATE ads SET title=COALESCE(?,title),category=COALESCE(?,category),product=COALESCE(?,product),landing=COALESCE(?,landing),starts=COALESCE(?,starts),ends=COALESCE(?,ends),approved=0 WHERE id=? AND owner=?", title, category, product, landing, starts, ends, id, owner);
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

    public boolean authorizeMerchant(String username) throws Exception {
        return Database.exec(connection,"UPDATE users SET role='merchant' WHERE username=? AND role='user' AND enabled=1",username)>0;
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

    public List<Map<String, Object>> findDelivery(String id, String who, String site) throws Exception {
        return Database.query(connection,
                "SELECT id,ad_id,site,reason,seen,clicked FROM deliveries WHERE id=? AND who=? AND site=?", id, who, site);
    }

    public List<Map<String, Object>> lockDelivery(String id, String who, String site) throws Exception {
        return Database.query(connection,
                "SELECT d.*,a.budget,a.spent,a.product FROM deliveries d JOIN ads a ON a.id=d.ad_id "
                        + "WHERE d.id=? AND d.who=? AND d.site=? FOR UPDATE", id, who, site);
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
