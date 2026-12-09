package demo.service;

import demo.dao.SiteDao;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.sql.SQLException;
import java.util.*;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/** Coordinates the current site's business operations for one request. */
public final class SiteService implements AutoCloseable {
    private final SiteDao dao = new SiteDao();

    public SiteService() throws SQLException {}

    @Override
    public void close() throws SQLException { dao.close(); }

    public Map<String, Object> login(String username, String password) throws Exception {
        var users = dao.findUser(username, hashPassword(password));
        if (users.isEmpty()) throw new SecurityException("账号或密码错误");
        return users.get(0);
    }

    public String issueCode(String username, String role, String target) throws Exception {
        String code = UUID.randomUUID().toString();
        dao.insertCode(code, username, role, target);
        return code;
    }

    public Map<String, Object> exchangeCode(String code, String target) throws Exception {
        return dao.inTransaction(() -> {
            var codes = dao.lockCode(code, target);
            if (codes.isEmpty()) throw new SecurityException("登录码失效");
            dao.deleteCode(code);
            return codes.get(0);
        });
    }

    public void addMember(String username, String password, String role) throws Exception {
        if (!List.of("merchant", "publisher", "user").contains(role)) {
            throw new IllegalArgumentException("角色错误");
        }
        dao.insertMember(username, hashPassword(password), role);
    }

    public void submitAd(String owner, String title, String category, String product,
                         String landing, String budgetValue) throws Exception {
        if (dao.findMerchant(owner).isEmpty()) throw new SecurityException("仅商家可提交");
        int budget = Integer.parseInt(budgetValue);
        if (budget < 11) throw new IllegalArgumentException("预算至少11分");
        URI link = URI.create(landing);
        if (!List.of("http", "https").contains(link.getScheme())) {
            throw new IllegalArgumentException("落地页地址无效");
        }
        dao.insertAd(owner, title, category, product, link.toString(), budget);
    }

    public Map<String, Object> selectAd(String who, String site) throws Exception {
        if (dao.activeSlots(site).isEmpty()) return Map.of("empty", true);
        var ad = AdService.select(dao, who, site);
        if (ad.containsKey("landing")) {
            String landing = ad.get("landing").toString();
            ad.put("landing", landing.replace("SHOP_URL", System.getenv("SHOP_URL")));
        }
        return ad;
    }

    public void recordAdEvent(String id, String type) throws Exception {
        if (!List.of("view", "click").contains(type)) throw new IllegalArgumentException("无效事件类型");
        AdService.event(dao, id, type.equals("click"));
    }

    public List<Map<String, Object>> listContent() throws Exception {
        return dao.listContent();
    }

    public void editContent(String id, String title, String category, String body, String active) throws Exception {
        dao.editContent(id, title, category, body, active);
    }

    public void deleteContent(String id) throws Exception {
        dao.deleteContent(id);
    }

    public void addContent(String title, String category, String body) throws Exception {
        dao.addContent(title, category, body);
    }

    public void recordBrowse(String who, String product, String category) throws Exception {
        dao.recordBrowse(who, product, category);
    }

    public List<Map<String, Object>> listAds(String username, String role) throws Exception {
        return dao.listAds(username, role);
    }

    public void reviewAd(String id, String approved, String reason) throws Exception {
        dao.reviewAd(id, approved, reason);
    }

    public void toggleAd(String id, String active, String username, String role) throws Exception {
        dao.toggleAd(id, active, username, role);
    }

    public void editAd(String id, String owner, String title, String category, String product, String landing, String starts, String ends) throws Exception {
        dao.editAd(id, owner, title, category, product, landing, starts, ends);
    }

    public List<Map<String, Object>> listSlots(String username, String role) throws Exception {
        return dao.listSlots(username, role);
    }

    public void saveSlot(String site, String name, String active) throws Exception {
        dao.saveSlot(site, name, active);
    }

    public List<Map<String, Object>> listProfiles() throws Exception {
        return dao.listProfiles();
    }

    public void clearProfile(String who) throws Exception {
        dao.clearProfile(who);
    }

    public List<Map<String, Object>> listMembers() throws Exception {
        return dao.listMembers();
    }

    public void toggleMember(String username, String enabled) throws Exception {
        dao.toggleMember(username, enabled);
    }

    public List<Map<String, Object>> stats(String username, String role) throws Exception {
        return dao.stats(username, role);
    }

    private static String hashPassword(String password) throws Exception {
        var spec = new PBEKeySpec(password.toCharArray(),
                "classroom-demo-salt".getBytes(StandardCharsets.UTF_8), 120000, 256);
        var key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec);
        return HexFormat.of().formatHex(key.getEncoded());
    }
}
