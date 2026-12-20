package com.zdesk.companion;

import android.app.*;
import android.content.Intent;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;
import java.util.Map;

/** Receives only user-visible text. Never starts any sharing or control service. */
public final class PhoneAlertService extends FirebaseMessagingService {
 @Override public void onNewToken(String token){PhoneAlerts.refresh(this,token);}
 @android.annotation.SuppressLint("MissingPermission")
 @Override public void onMessageReceived(RemoteMessage remote){
  Map<String,String> data=remote.getData();
  if(!PhoneAlerts.enabled(this)||!PhoneAlerts.permitted(this)
    ||!"zdesk_text_alert".equals(data.get("kind"))
    ||!PhoneAlerts.prefs(this).getString("device_id","").equals(data.get("device_id")))return;
  String title=data.get("title"), message=data.get("message");
  if(title==null||message==null||title.isEmpty()||title.length()>80||message.isEmpty()||message.length()>240)return;
  PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),
   PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  Notification notification=new Notification.Builder(this,PhoneAlerts.CHANNEL)
   .setSmallIcon(R.drawable.zdesk_notification).setContentTitle(title).setContentText(message)
   .setStyle(new Notification.BigTextStyle().bigText(message)).setVisibility(Notification.VISIBILITY_PRIVATE)
   .setContentIntent(open).setAutoCancel(true).build();
  getSystemService(NotificationManager.class).notify("zdesk_text_alert",(int)(System.currentTimeMillis()&0x7fffffff),notification);
 }
}
