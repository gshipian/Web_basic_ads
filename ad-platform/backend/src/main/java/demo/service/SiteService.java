package demo.service;

import demo.dao.SiteDao;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.sql.SQLException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.util.*;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/** Coordinates the current site's business operations for one request. */
public final class SiteService implements AutoCloseable {
    private final SiteDao dao = new SiteDao();

    public SiteService() throws SQLException {}

    @Override
    public void close() throws SQLException { dao.close(); }

    private static final SecureRandom RANDOM = new SecureRandom();
    private static final byte[] LEGACY_SALT = "classroom-demo-salt".getBytes(StandardCharsets.UTF_8);

    public Map<String, Object> login(String username, String password) throws Exception {
        if (username.length() > 60 || password.isEmpty() || password.length() > 128) {
            throw new SecurityException("账号或密码错误");
        }
        var users = dao.findEnabledUser(username.strip());
        if (users.isEmpty() || !verifyPassword(password, users.get(0).get("password_hash").toString())) {
            throw new SecurityException("账号或密码错误");
        }
        return users.get(0);
    }

    public void register(String username, String password, String phone) throws Exception {
        createAccount(username, password, phone, "user");
    }

    public boolean isCurrentAccount(String username, String phone, String role) throws Exception {
        return dao.isEnabledAccount(username, phone, role);
    }

    public void addMember(String username, String password, String phone, String role) throws Exception {
        if (!List.of("merchant", "publisher", "user").contains(role)) {
            throw new IllegalArgumentException("角色错误");
        }
        createAccount(username, password, phone, role);
    }

    private void createAccount(String username, String password, String phone, String role) throws Exception {
        username = username.strip();
        if (username.length() < 3 || username.length() > 60 || username.chars().anyMatch(Character::isISOControl)) {
            throw new IllegalArgumentException("账号长度须为 3–60 个字符");
        }
        if (password.length() < 6 || password.length() > 128) {
            throw new IllegalArgumentException("密码长度须为 6–128 个字符");
        }
        String canonicalPhone = normalizePhone(phone);
        byte[] salt = new byte[16];
        RANDOM.nextBytes(salt);
        String hash = HexFormat.of().formatHex(salt) + ":" + hashPassword(password, salt);
        dao.insertMember(canonicalPhone, username, hash, role);
    }

    public static String normalizePhone(String phone) {
        String value = phone.strip();
        if (value.startsWith("+86")) value = value.substring(3).strip();
        if (!value.matches("1[3-9][0-9]{9}")) {
            throw new IllegalArgumentException("请输入有效的 11 位中国大陆手机号");
        }
        return value;
    }

    public static String phoneIdentity(String phone, String key) throws Exception {
        if (key == null || key.isBlank()) throw new IllegalStateException("广告身份服务未配置");
        Mac hmac = Mac.getInstance("HmacSHA256");
        hmac.init(new SecretKeySpec(key.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        return "p:" + HexFormat.of().formatHex(
                hmac.doFinal(("ads-phone:" + normalizePhone(phone)).getBytes(StandardCharsets.UTF_8)));
    }

    public String linkedAdvertiser(String shopAccount) throws Exception {
        if (shopAccount == null || shopAccount.isBlank()) throw new SecurityException("缺少商城商家身份");
        return dao.findLinkedAdvertiser(shopAccount).stream()
                .map(row -> row.get("platform_user").toString())
                .findFirst()
                .orElseThrow(() -> new SecurityException("该商城账号尚未关联平台广告商"));
    }

    public void linkAdvertiser(String shopAccount,String phone,String username,String password) throws Exception {
        if (shopAccount==null || shopAccount.isBlank()) throw new SecurityException("缺少商城商家身份");
        var account=login(username,password);
        if (!"merchant".equals(account.get("role")) || !normalizePhone(phone).equals(account.get("phone")))
            throw new SecurityException("须使用已授权且绑定相同手机号的广告商账号");
        String platformAccount=account.get("username").toString();
        var existing=dao.findLinkedAdvertiser(shopAccount);
        if (!existing.isEmpty()) {
            if (platformAccount.equals(existing.get(0).get("platform_user"))) return;
            throw new SecurityException("商城账号已关联其他广告商，不允许自行更换");
        }
        if (!dao.findLinkedShop(platformAccount).isEmpty()) throw new SecurityException("广告商已关联其他商城账号");
        dao.insertAdvertiserLink(shopAccount,platformAccount);
    }

    public String linkedShop(String platformAccount) throws Exception {
        return dao.findLinkedShop(platformAccount).stream().map(row->row.get("shop_user").toString()).findFirst().orElse(null);
    }

    /** Direct ad submissions require an explicit link to a currently enabled shop merchant. */
    public void requireLinkedShopAuthorization(String platformAccount) throws Exception {
        String shopAccount = linkedShop(platformAccount);
        if (shopAccount == null || shopAccount.isBlank())
            throw new SecurityException("请先关联电商平台商家账户");

        String shop = System.getenv().getOrDefault("SHOP_INTERNAL", System.getenv("SHOP_URL"));
        String key = System.getenv("INTERNAL_KEY");
        if (shop == null || shop.isBlank() || key == null || key.isBlank())
            throw new SecurityException("暂时无法核验关联商家身份");
        var request = java.net.http.HttpRequest.newBuilder(URI.create(shop + "/api/shop-advertiser-authorization"))
                .timeout(java.time.Duration.ofSeconds(5)).header("X-Key", key)
                .header("X-Site", "platform")
                .header("X-Shop-Account", java.net.URLEncoder.encode(shopAccount, StandardCharsets.UTF_8))
                .GET().build();
        try {
            var response = ShopVerifier.CLIENT.send(request, java.net.http.HttpResponse.BodyHandlers.discarding());
            if (response.statusCode() == 403)
                throw new SecurityException("关联的电商商家未启用或不具有商家权限");
            if (response.statusCode() != 204)
                throw new SecurityException("暂时无法核验关联商家身份");
        } catch (java.io.IOException unavailable) {
            throw new SecurityException("暂时无法核验关联商家身份");
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new SecurityException("暂时无法核验关联商家身份");
        }
    }

    private static final class ShopVerifier {
        private static final java.net.http.HttpClient CLIENT = java.net.http.HttpClient.newHttpClient();
    }

    public long submitAd(String owner, String title, String category, String product,
                         String landing, String budgetValue) throws Exception {
        if (!dao.isEnabledMerchant(owner)) throw new SecurityException("需要已启用的平台广告商账号");
        int budget = Integer.parseInt(budgetValue);
        if (budget < 11) throw new IllegalArgumentException("预算至少11分");
        URI link = URI.create(landing);
        if (!List.of("http", "https").contains(link.getScheme())) {
            throw new IllegalArgumentException("落地页地址无效");
        }
        return dao.insertAd(owner, title, category, product, link.toString(), budget);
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

    public boolean recordAdEvent(String id, String who, String site, String type) throws Exception {
        if (!List.of("view", "click").contains(type)) throw new IllegalArgumentException("无效事件类型");
        return AdService.event(dao, id, who, site, type.equals("click"));
    }

    public List<Map<String, Object>> listContent() throws Exception {
        return dao.listContent();
    }

    public Map<String, Object> findContent(String id) throws Exception {
        return dao.findContent(id).stream().findFirst().orElse(null);
    }

    public void editContent(String id, String title, String category, String body, String active) throws Exception {
        dao.editContent(id, title, category, body, active);
    }

    public void deleteContent(String id) throws Exception {
        dao.deleteContent(id);
    }

    public long addContent(String title, String category, String body) throws Exception {
        return dao.addContent(title, category, body);
    }

    public long recordBrowse(String who, String product, String category) throws Exception {
        return dao.recordBrowse(who, product, category);
    }

    public List<Map<String, Object>> listAds(String username, String role) throws Exception {
        return dao.listAds(username, role);
    }

    public Map<String, Object> findAd(String id, String username, String role) throws Exception {
        return dao.findAd(id, username, role).stream().findFirst().orElse(null);
    }

    public Map<String, Object> findDelivery(String id, String who, String site) throws Exception {
        return dao.findDelivery(id, who, site).stream().findFirst().orElse(null);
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

    public void authorizeMerchant(String username) throws Exception {
        if (!dao.authorizeMerchant(username)) throw new IllegalArgumentException("只能授权启用的普通平台账户");
    }

    public void toggleMember(String username, String enabled) throws Exception {
        dao.toggleMember(username, enabled);
    }

    public List<Map<String, Object>> stats(String username, String role) throws Exception {
        return dao.stats(username, role);
    }

    private static boolean verifyPassword(String password, String stored) throws Exception {
        int separator = stored.indexOf(':');
        byte[] salt = separator < 0 ? LEGACY_SALT : HexFormat.of().parseHex(stored.substring(0, separator));
        String expected = separator < 0 ? stored : stored.substring(separator + 1);
        String actual = hashPassword(password, salt);
        return MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8), actual.getBytes(StandardCharsets.UTF_8));
    }

    private static String hashPassword(String password, byte[] salt) throws Exception {
        var spec = new PBEKeySpec(password.toCharArray(), salt, 120000, 256);
        try {
            var key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec);
            return HexFormat.of().formatHex(key.getEncoded());
        } finally {
            spec.clearPassword();
        }
    }

}
