package demo.service;

import demo.dao.SiteDao;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.math.BigDecimal;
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
import javax.imageio.ImageIO;
import javax.imageio.stream.MemoryCacheImageInputStream;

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

    public long submitAd(String phone, String title, String category, String product,
                         String landing, String budgetValue) throws Exception {
        var merchants = dao.findMerchantByPhone(phone);
        if (merchants.isEmpty()) throw new SecurityException("请使用与平台商家账号绑定的手机号提交");
        String owner = merchants.get(0).get("username").toString();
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

    public void recordAdEvent(String id, String type) throws Exception {
        if (!List.of("view", "click").contains(type)) throw new IllegalArgumentException("无效事件类型");
        AdService.event(dao, id, type.equals("click"));
    }

    public List<Map<String, Object>> listContent(String owner) throws Exception {
        return dao.listContent(owner);
    }

    public byte[] findProductImage(String id, String owner) throws Exception {
        return dao.findProductImage(id, owner);
    }

    public Map<String, Object> findContent(String id, String owner) throws Exception {
        return dao.findContent(id, owner).stream().findFirst().orElse(null);
    }

    public boolean editContent(String id, String owner, String title, String category, String body, String active,
                            String price, String picture, boolean removeImage) throws Exception {
        byte[] image = productImage(picture);
        return dao.editContent(id, owner, title, category, body, active, priceCents(price), image, removeImage && image == null);
    }

    public boolean deleteContent(String id, String owner) throws Exception {
        return dao.deleteContent(id, owner);
    }

    public long addContent(String owner, String title, String category, String body, String price, String picture) throws Exception {
        return dao.addContent(owner, title, category, body, priceCents(price), productImage(picture));
    }

    static Integer priceCents(String price) {
        if (price.isBlank()) return null;
        if (!price.matches("[0-9]{1,7}(\\.[0-9]{1,2})?")) {
            throw new IllegalArgumentException("商品价格须为 0 至 9,999,999.99 元，最多两位小数");
        }
        return new BigDecimal(price).movePointRight(2).intValueExact();
    }

    static byte[] productImage(String picture) throws IOException {
        if (picture.isEmpty()) return null;
        final int maxBytes = 1024 * 1024;
        if (picture.length() > (maxBytes * 4 + 2) / 3) {
            throw new IllegalArgumentException("处理后的商品图片不能超过 1 MB");
        }
        byte[] bytes = Base64.getUrlDecoder().decode(picture);
        try (var stream = new MemoryCacheImageInputStream(new ByteArrayInputStream(bytes))) {
            var readers = ImageIO.getImageReaders(stream);
            if (readers.hasNext()) {
                var reader = readers.next();
                try {
                    reader.setInput(stream);
                    if (reader.getFormatName().equalsIgnoreCase("JPEG")
                            && reader.getWidth(0) <= 1200 && reader.getHeight(0) <= 1200
                            && reader.read(0) != null) return bytes;
                } finally {
                    reader.dispose();
                }
            }
        } catch (IOException invalid) {
            throw new IllegalArgumentException("无法读取商品图片，请重新选择", invalid);
        }
        throw new IllegalArgumentException("商品图片格式或尺寸无效");
    }

    public long recordBrowse(String who, String product, String category) throws Exception {
        return dao.recordBrowse(who, product, category);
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
