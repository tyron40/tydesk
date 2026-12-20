package com.zdesk.companion;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.Build;
import com.google.android.gms.tasks.Tasks;
import com.google.firebase.messaging.FirebaseMessaging;
import org.json.JSONObject;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

/** Explicitly enabled notification-only enrollment. Does not start sharing. */
final class PhoneAlerts {
 static final String SERVER="https://zdesk-backup.onrender.com";
 static final String CHANNEL="zdesk_phone_alerts";
 static final ExecutorService worker=Executors.newSingleThreadExecutor();
 static final AtomicInteger generation=new AtomicInteger();
 static android.content.SharedPreferences prefs(Context c){return c.getSharedPreferences("phone_alerts",0);}
 static boolean enabled(Context c){return prefs(c).getBoolean("enabled",false);}
 static String status(Context c){return prefs(c).getString("status","Phone alerts are off. Enable to receive dashboard messages without sharing.");}
 static void status(Context c,String s){prefs(c).edit().putString("status",s).apply();}
 static void channel(Context c){
  c.getSystemService(NotificationManager.class).createNotificationChannel(
   new NotificationChannel(CHANNEL,"ZDesk phone alerts",NotificationManager.IMPORTANCE_HIGH));
 }
 static boolean permitted(Context c){
  NotificationManager m=c.getSystemService(NotificationManager.class);
  channel(c);
  return (Build.VERSION.SDK_INT<33||c.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED)
   &&m.areNotificationsEnabled()&&m.getNotificationChannel(CHANNEL).getImportance()!=NotificationManager.IMPORTANCE_NONE;
 }
 static JSONObject pairing(Context c,String code) throws Exception {
  // Prefer the actual sharing connection, not a separate alert-only enrollment.
  String sharing=Vault.load(c);
  if(sharing!=null){
   JSONObject saved=new JSONObject(sharing);
   if(SERVER.equals(saved.optString("url")))return saved;
  }
  if(code.isEmpty()){
   String old=Vault.loadAlerts(c);
   if(old!=null){
    JSONObject saved=new JSONObject(old);
    if(SERVER.equals(saved.optString("url")))return saved;
   }
   throw new IllegalStateException("Enter a connection code from the ZDesk Backup dashboard.");
  }
  JSONObject body=new JSONObject().put("code",code).put("name",Build.MANUFACTURER+" "+Build.MODEL+" (Android)");
  JSONObject pair=new JSONObject(new Api(SERVER,null).json("/api/enroll","POST",body));
  pair.put("url",SERVER);
  return pair;
 }
 static void register(JSONObject pair,String token)throws Exception{
  new Api(SERVER,pair.getString("token")).json("/api/devices/"+pair.getString("id")+"/push-registration","PUT",new JSONObject().put("token",token));
 }
 static void unregister(JSONObject pair)throws Exception{
  new Api(SERVER,pair.getString("token")).json("/api/devices/"+pair.getString("id")+"/push-registration","DELETE",null);
 }
 static void enable(Context context,String code){
  Context c=context.getApplicationContext();
  final int request=generation.incrementAndGet();
  if(!permitted(c)){status(c,"Enable Android notifications for ZDesk first.");return;}
  prefs(c).edit().putBoolean("enabled",false).remove("device_id").apply();
  status(c,"Registering phone alerts…");
  worker.execute(()->{
   if(request!=generation.get())return;
   try{
    JSONObject pair=pairing(c,code);
    // Preserve any existing sharing enrollment; alerts have their own encrypted copy.
    String old=Vault.loadAlerts(c);
    if(old!=null){
     JSONObject previous=new JSONObject(old);
     if(!previous.getString("id").equals(pair.getString("id")))try{unregister(previous);}catch(Exception ignored){}
    }
    Vault.saveAlerts(c,pair.toString());
    FirebaseMessaging f=FirebaseMessaging.getInstance();
    f.setAutoInitEnabled(true);
    String token=Tasks.await(f.getToken(),30,TimeUnit.SECONDS);
    if(request!=generation.get()||!permitted(c))return;
    register(pair,token);
    if(request!=generation.get()){try{unregister(pair);}catch(Exception ignored){}return;}
    prefs(c).edit().putBoolean("enabled",true).putString("device_id",pair.getString("id")).apply();
    status(c,"Phone alerts enabled · ZDesk can be minimized or closed. No sharing is started.");
   }catch(Exception e){
    if(request!=generation.get())return;
    prefs(c).edit().putBoolean("enabled",false).remove("device_id").apply();
    FirebaseMessaging.getInstance().setAutoInitEnabled(false);
    status(c,e instanceof IllegalStateException?e.getMessage():"Could not register phone alerts. Check the Backup dashboard, connection code and internet, then retry.");
   }
  });
 }
 static void disable(Context context){
  Context c=context.getApplicationContext();generation.incrementAndGet();
  prefs(c).edit().putBoolean("enabled",false).remove("device_id").apply();
  status(c,"Phone alerts off · removing registration…");
  worker.execute(()->{
   boolean removed=false;
   try{
    String raw=Vault.loadAlerts(c);
    if(raw!=null)unregister(new JSONObject(raw));
    removed=true;
   }catch(Exception e){if(e instanceof Api.Failure&&((Api.Failure)e).code==401)removed=true;}
   try{
    FirebaseMessaging f=FirebaseMessaging.getInstance();
    f.setAutoInitEnabled(false);
    Tasks.await(f.deleteToken(),30,TimeUnit.SECONDS);
    removed=true;
   }catch(Exception ignored){}
   if(removed){Vault.forgetAlerts(c);status(c,"Phone alerts are off.");}
   else status(c,"Phone alerts are off locally. Tap Disable again to remove the server registration when online.");
  });
 }
 static void refresh(Context context,String newToken){
  Context c=context.getApplicationContext();
  if(!enabled(c))return;
  worker.execute(()->{
   if(!enabled(c))return;
   if(!permitted(c)){disable(c);return;}
   try{
    String raw=Vault.loadAlerts(c);if(raw==null){disable(c);return;}
    JSONObject pair=new JSONObject(raw);
    String token=newToken!=null?newToken:Tasks.await(FirebaseMessaging.getInstance().getToken(),30,TimeUnit.SECONDS);
    if(!enabled(c))return;
    register(pair,token);
    status(c,"Phone alerts enabled · no sharing is started.");
   }catch(Exception e){
    if(e instanceof Api.Failure&&((Api.Failure)e).code==401)disable(c);
    else status(c,"Phone alerts enabled · registration refresh pending. Reopen ZDesk when online.");
   }
  });
 }
}
