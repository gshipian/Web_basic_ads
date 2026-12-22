package demo.dao;
import java.sql.*;import java.util.*;
public class Database {
 public static Connection open() throws SQLException {
  // Tomcat may initialize DriverManager before the WAR's JDBC library is visible.
  try { Class.forName("com.mysql.cj.jdbc.Driver"); }
  catch (ClassNotFoundException e) { throw new SQLException("MySQL JDBC driver missing from the application", e); }
  return DriverManager.getConnection(System.getenv("DB_URL"),System.getenv("DB_USER"),System.getenv("DB_PASSWORD"));
 }
 public static List<Map<String,Object>> query(Connection c,String sql,Object... args)throws Exception{try(var p=c.prepareStatement(sql)){bind(p,args);try(var r=p.executeQuery()){var rows=new ArrayList<Map<String,Object>>();while(r.next()){var row=new LinkedHashMap<String,Object>();for(int i=1;i<=r.getMetaData().getColumnCount();i++)row.put(r.getMetaData().getColumnLabel(i),r.getObject(i));rows.add(row);}return rows;}}}
 public static int exec(Connection c,String sql,Object... args)throws Exception{try(var p=c.prepareStatement(sql)){bind(p,args);return p.executeUpdate();}}
 public static long insert(Connection connection, String sql, Object... args) throws SQLException {
  try (var statement = connection.prepareStatement(sql, Statement.RETURN_GENERATED_KEYS)) {
   bind(statement, args);
   statement.executeUpdate();
   try (var keys = statement.getGeneratedKeys()) {
    if (keys.next()) return keys.getLong(1);
    throw new SQLException("Insert did not return a generated key");
   }
  }
 }
 static void bind(PreparedStatement p,Object[] a)throws SQLException{for(int i=0;i<a.length;i++)p.setObject(i+1,a[i]);}
}
