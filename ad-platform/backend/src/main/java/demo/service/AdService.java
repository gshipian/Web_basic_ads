package demo.service;

import demo.dao.SiteDao;
import java.util.*;

final class AdService {
    static Map<String, Object> select(SiteDao dao, String who, String site) throws Exception {
        var ads = dao.eligibleAds();
        List<Map<String, Object>> history = who.startsWith("guest:") ? List.of() : dao.recentHistory(who);
        var scores = new LinkedHashMap<String, Integer>();
        for (var event : history) scores.merge(event.get("category").toString(), 1, Integer::sum);

        Map<String, Object> best = null;
        int rank = -1;
        Collections.shuffle(ads);
        for (var ad : ads) {
            String category = ad.get("category").toString();
            int recency = 0;
            for (int i = 0; i < history.size(); i++) {
                if (category.equals(history.get(i).get("category").toString())) {
                    recency = history.size() - i;
                    break;
                }
            }
            int score = scores.getOrDefault(category, 0) * 100 + recency;
            if (!history.isEmpty() && ad.get("product").toString().equals(history.get(0).get("product").toString())) {
                score += 100000;
            }
            if (score > rank) {
                rank = score;
                best = ad;
            }
        }
        if (best == null) return Map.of("empty", true);

        String reason = rank >= 100000 ? "最近浏览商品" : rank > 0 ? "兴趣分类匹配" : "通用广告";
        String id = UUID.randomUUID().toString();
        dao.insertDelivery(id, best.get("id"), site, who, reason);
        var creative = new LinkedHashMap<String, Object>();
        for (String field : List.of("id", "title", "category", "product", "landing")) {
            creative.put(field, best.get(field));
        }
        creative.put("delivery", id);
        creative.put("reason", reason);
        return creative;
    }

    static boolean event(SiteDao dao, String id, String who, String site, boolean click) throws Exception {
        return dao.inTransaction(() -> {
            var rows = dao.lockDelivery(id, who, site);
            if (rows.isEmpty()) return false;
            var delivery = rows.get(0);
            String flag = click ? "clicked" : "seen";
            int price = click ? 10 : 1;
            if (((Number) delivery.get(flag)).intValue() == 0) {
                int balance = ((Number) delivery.get("budget")).intValue()
                        - ((Number) delivery.get("spent")).intValue();
                int charge = balance >= price ? price : 0;
                dao.markDelivery(id, click, charge);
                dao.addSpend(delivery.get("ad_id"), charge);
            }
            return true;
        });
    }
}
