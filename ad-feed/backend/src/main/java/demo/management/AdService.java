package demo.management;
import demo.Dao.Database;import java.sql.*;import java.util.*;
public class AdService {
 public static Map<String,Object> select(Connection c,String who,String site)throws Exception{
  var ads=Database.query(c,"SELECT * FROM ads WHERE owner IN (SELECT username FROM users WHERE enabled=1) AND approved=1 AND active=1 AND spent+11<=budget AND starts<=CURRENT_TIMESTAMP AND ends>CURRENT_TIMESTAMP ORDER BY id");
  var history=Database.query(c,"SELECT product,category FROM events WHERE who=? ORDER BY id DESC LIMIT 20",who);
  var scores=new LinkedHashMap<String,Integer>();for(var e:history)scores.merge(e.get("category").toString(),1,Integer::sum);
  Map<String,Object> best=null;int rank=-1;String reason="通用广告";
  Collections.shuffle(ads);for(var a:ads){String category=a.get("category").toString();int recency=0;for(int i=0;i<history.size();i++)if(category.equals(history.get(i).get("category").toString())){recency=history.size()-i;break;}int s=scores.getOrDefault(category,0)*100+recency;if(!history.isEmpty()&&a.get("product").toString().equals(history.get(0).get("product").toString()))s+=100000;if(s>rank){rank=s;best=a;}}
  if(best==null)return Map.of("empty",true);
  if(rank>=100000)reason="最近浏览商品";else if(rank>0)reason="兴趣分类匹配";
  String id=UUID.randomUUID().toString();Database.exec(c,"INSERT INTO deliveries(id,ad_id,site,who,reason) VALUES(?,?,?,?,?)",id,best.get("id"),site,who,reason);
  best.put("delivery",id);best.put("reason",reason);return best;
 }
 public static void event(Connection c,String id,boolean click)throws Exception{
  c.setAutoCommit(false);try{var rows=Database.query(c,"SELECT d.*,a.budget,a.spent FROM deliveries d JOIN ads a ON a.id=d.ad_id WHERE d.id=? FOR UPDATE",id);if(rows.isEmpty())throw new IllegalArgumentException("无效分发记录");var r=rows.get(0);String flag=click?"clicked":"seen";int price=click?10:1;if(((Number)r.get(flag)).intValue()==0){int charge=((Number)r.get("budget")).intValue()-((Number)r.get("spent")).intValue()>=price?price:0;Database.exec(c,"UPDATE deliveries SET "+flag+"=1,charge=charge+? WHERE id=?",charge,id);Database.exec(c,"UPDATE ads SET spent=spent+? WHERE id=?",charge,r.get("ad_id"));}c.commit();}catch(Exception e){c.rollback();throw e;}finally{c.setAutoCommit(true);}
 }
}