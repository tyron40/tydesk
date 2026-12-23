package com.zdesk.companion;
import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.graphics.*;
import android.hardware.display.*;
import android.media.*;
import android.media.projection.*;
import android.os.*;
import android.util.DisplayMetrics;
import android.view.WindowManager;
import android.net.Uri;
import android.database.Cursor;
import android.provider.OpenableColumns;
import org.json.*;
import java.io.*;
import java.nio.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
public class ShareService extends Service {
 static volatile ShareService current;
 static boolean currentCamera(){return current!=null&&current.camera;}
 static volatile boolean active=false,projectionActive=false,allowControl=false;
 static volatile int deviceWidth=1080,deviceHeight=1920;
 volatile boolean running=false;boolean mic,screen,files;volatile boolean camera;CameraFeed cameraFeed;Api api;String id,url;JSONObject enrollment;
 MediaProjection projection;VirtualDisplay display;ImageReader reader;HandlerThread captureThread;Handler capture;final Handler main=new Handler(Looper.getMainLooper());
 final AtomicReference<byte[]> frame=new AtomicReference<>();
 volatile long lastCaptureAt=0,lastUploadAt=0;
 long lastDiagnosticAt=0,lastFailureLogAt=0,lastCaptureErrorAt=0;
 Boolean previousInteractive=null,previousLocked=null;
 long lastPowerCheck=0;
 final String displayWakeSession=UUID.randomUUID().toString().replace("-","");
 PowerManager.WakeLock wakeConnection;
 PowerManager.WakeLock wakeDisplay;
 boolean displayReady(){PowerManager power=(PowerManager)getSystemService(POWER_SERVICE);KeyguardManager keyguard=(KeyguardManager)getSystemService(KEYGUARD_SERVICE);return power!=null&&power.isInteractive()&&keyguard!=null&&!keyguard.isKeyguardLocked();}
 void reportDisplayState(){long now=SystemClock.elapsedRealtime();if(now-lastPowerCheck<1000)return;lastPowerCheck=now;PowerManager power=(PowerManager)getSystemService(POWER_SERVICE);KeyguardManager keyguard=(KeyguardManager)getSystemService(KEYGUARD_SERVICE);boolean interactive=power!=null&&power.isInteractive(),locked=keyguard!=null&&keyguard.isKeyguardLocked();if(previousInteractive==null||previousInteractive!=interactive||previousLocked==null||previousLocked!=locked){previousInteractive=interactive;previousLocked=locked;if(screen&&projectionActive){if(!interactive||locked){allowControl=false;notice(locked?"Display locked · screen control paused.":canWakeDisplay()?"Display asleep · use Wake Screen in the dashboard.":"Display asleep · screen control paused.");}else notice("Display awake · authorized screen sharing active.");}android.util.Log.i(DIAG_TAG,"display interactive="+interactive+" locked="+locked+" projectionActive="+projectionActive+" captureAge="+age(lastCaptureAt)+" uploadAge="+age(lastUploadAt));}}
 static final String DIAG_TAG="ZDeskStream";
 String age(long stamp){return stamp==0?"none":(SystemClock.elapsedRealtime()-stamp)+"ms";}
 final AudioPackets audio=new AudioPackets();
 final ExecutorService workers=Executors.newFixedThreadPool(6);
 long encodedAt=0;int width,height,density;Map<String,Uri> shares=new HashMap<>();Set<String> finished=new HashSet<>();
 final String channel="zdesk-sharing";
 public IBinder onBind(Intent intent){return null;}
 public int onStartCommand(Intent intent,int flags,int startId){
  if(intent==null){stopSelf();return START_NOT_STICKY;}if("stop-camera".equals(intent.getAction())){stopCamera();return START_NOT_STICKY;}if("stop".equals(intent.getAction())){stopSelf();return START_NOT_STICKY;}if(running)return START_NOT_STICKY;
  camera=intent.getBooleanExtra("camera",false);screen=intent.getBooleanExtra("screen",true);mic=intent.getBooleanExtra("mic",false);files=getSharedPreferences("options",0).getBoolean("files",false);
  ((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(new NotificationChannel(channel,"ZDesk active sharing",NotificationManager.IMPORTANCE_LOW));
  int types=screen?ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION:0;if(mic)types|=ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;if(camera&&Build.VERSION.SDK_INT>=30)types|=ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA;if(types==0)types=ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC;
  if(Build.VERSION.SDK_INT>=29)startForeground(42,notification("Starting sharing…"),types);else startForeground(42,notification("Starting sharing…"));
  current=this;running=true;active=true;url=intent.getStringExtra("url");String code=intent.getStringExtra("code");
  try{if(screen){MediaProjectionManager manager=(MediaProjectionManager)getSystemService(MEDIA_PROJECTION_SERVICE);projection=manager.getMediaProjection(intent.getIntExtra("result",0),(Intent)intent.getParcelableExtra("data"));if(projection==null)throw new IllegalStateException("Approve screen sharing first");captureThread=new HandlerThread("ZDesk capture");captureThread.start();capture=new Handler(captureThread.getLooper());projection.registerCallback(new MediaProjection.Callback(){public void onStop(){projectionActive=false;allowControl=false;main.post(()->{notice("Screen sharing ended. Open ZDesk to approve a new session.");stopSelf();});}public void onCapturedContentResize(int w,int h){if(capture!=null)capture.post(()->resize(w,h));}},main);DisplayMetrics metrics=new DisplayMetrics();((WindowManager)getSystemService(WINDOW_SERVICE)).getDefaultDisplay().getRealMetrics(metrics);density=metrics.densityDpi;deviceWidth=metrics.widthPixels;deviceHeight=metrics.heightPixels;resize(deviceWidth,deviceHeight);projectionActive=true;}}
  catch(Exception e){notice("Cannot start screen sharing: "+e.getClass().getSimpleName());stopSelf();return START_NOT_STICKY;}
  keepWakeConnection();
   if(camera){try{cameraFeed=new CameraFeed(this,()->main.post(()->{camera=false;notice("Camera unavailable · check permission and other apps. Stop sharing to end access.");}));cameraFeed.start(intent.getBooleanExtra("camera_front",false),intent.getIntExtra("camera_rotation",0));notice("Camera sharing ON · use Stop camera or Stop sharing");}catch(Exception e){camera=false;if(cameraFeed!=null)cameraFeed.close();notice("Camera unavailable · selected camera or permission is unavailable");}}
  workers.execute(()->connect(code));return START_NOT_STICKY;
 }
 Notification notification(String text){PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,ShareService.class).setAction("stop"),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);return new Notification.Builder(this,channel).setContentTitle(camera?"ZDesk · camera sharing ON":"ZDesk · sharing active").setContentText(text).setSmallIcon(R.drawable.zdesk_notification).setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true).addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel,"Stop sharing",stop).build()).build();}
 void notice(String text){getSharedPreferences("options",0).edit().putString("status",text).apply();if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)return;if(running)((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).notify(42,notification(text));}
 void resize(int w,int h){if(!running||projection==null||w<=0||h<=0)return;deviceWidth=w;deviceHeight=h;float scale=Math.min(1,960f/Math.max(w,h));int nw=Math.max(2,(int)(w*scale)),nh=Math.max(2,(int)(h*scale));if(reader!=null&&nw==width&&nh==height)return;width=nw;height=nh;
  ImageReader next=ImageReader.newInstance(width,height,PixelFormat.RGBA_8888,2);ImageReader old=reader;reader=next;
  next.setOnImageAvailableListener(r->{try(Image image=r.acquireLatestImage()){if(image==null||!running)return;if(android.os.SystemClock.elapsedRealtime()-encodedAt<80)return;encodedAt=android.os.SystemClock.elapsedRealtime();Image.Plane p=image.getPlanes()[0];int padded=image.getWidth()+(p.getRowStride()-p.getPixelStride()*image.getWidth())/p.getPixelStride();Bitmap full=Bitmap.createBitmap(padded,image.getHeight(),Bitmap.Config.ARGB_8888);full.copyPixelsFromBuffer(p.getBuffer());Bitmap cropped=Bitmap.createBitmap(full,0,0,image.getWidth(),image.getHeight());ByteArrayOutputStream out=new ByteArrayOutputStream();cropped.compress(Bitmap.CompressFormat.JPEG,46,out);frame.set(out.toByteArray());lastCaptureAt=SystemClock.elapsedRealtime();if(cropped!=full)cropped.recycle();full.recycle();}catch(Exception e){long now=SystemClock.elapsedRealtime();if(lastCaptureErrorAt==0||now-lastCaptureErrorAt>=5000){lastCaptureErrorAt=now;android.util.Log.w(DIAG_TAG,"capture failed: "+e.getClass().getSimpleName()+" captureAge="+age(lastCaptureAt));}notice("Capture interrupted; stop and restart sharing if it persists.");}},capture);
  if(display==null)display=projection.createVirtualDisplay("ZDesk",width,height,density,DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,next.getSurface(),null,capture);else{display.resize(width,height,density);display.setSurface(next.getSurface());}if(old!=null)old.close();
 }
 void connect(String code){try{
  String saved=Vault.load(this);enrollment=saved==null?null:new JSONObject(saved);if(code!=null&&!code.isEmpty()||enrollment==null||!url.equals(enrollment.optString("url"))){JSONObject body=new JSONObject().put("code",code).put("name",Build.MANUFACTURER+" "+Build.MODEL+" (Android)");enrollment=new JSONObject(new Api(url,null).json("/api/enroll","POST",body));enrollment.put("url",url);Vault.save(this,enrollment.toString());}
  id=enrollment.getString("id");api=new Api(url,enrollment.getString("token"));loadShares();notice("Screen: "+screen+" · microphone: "+mic+" · camera: "+camera+" · selected files: "+files);
  if(camera)workers.execute(this::cameraUploads);workers.execute(this::commands);workers.execute(this::checkRemoval);if(mic)workers.execute(this::microphone);if(files)workers.execute(this::exchange);
  byte[] lastFrame=null;long lastSent=0;while(running){try{reportDisplayState();byte[] jpeg=frame.getAndSet(null);boolean freshCapture=jpeg!=null;if(!screen&&SystemClock.elapsedRealtime()-lastSent>=1000)jpeg=statusFrame();if(jpeg!=null)lastFrame=jpeg;else if(lastFrame!=null&&SystemClock.elapsedRealtime()-lastSent>=3500)jpeg=lastFrame;if(jpeg!=null){allowControl=screen&&projectionActive&&displayReady()&&getSharedPreferences("options",0).getBoolean("control",false)&&ControlService.current!=null;Map<String,String> headers=new HashMap<>();headers.put("Content-Type","image/jpeg");headers.put("X-Allow-Camera",camera&&cameraFeed!=null&&cameraFeed.ready?"yes":"no");headers.put("X-Allow-Control",allowControl?"yes":"no");headers.put("X-Allow-Audio",mic?"yes":"no");headers.put("X-Allow-Files",files?"yes":"no");headers.put("X-TyDesk-Protocol","2");headers.put("X-Companion-Platform","android");headers.put("X-Companion-Removal","1");headers.put("X-Display-Wake-Session",sleepingDisplaySession());api.call(base()+"/frame","POST",jpeg,headers);lastSent=SystemClock.elapsedRealtime();lastUploadAt=lastSent;if(lastDiagnosticAt==0||lastSent-lastDiagnosticAt>=5000){lastDiagnosticAt=lastSent;android.util.Log.i(DIAG_TAG,"upload OK source="+(screen?(freshCapture?"fresh":"cached"):"status")+" bytes="+jpeg.length+" captureAge="+age(lastCaptureAt));}}else pause(10); }catch(Exception e){if(revoked(e))break;String reason=e instanceof Api.Failure?"HTTP "+((Api.Failure)e).code:e.getClass().getSimpleName();long now=SystemClock.elapsedRealtime();if(lastFailureLogAt==0||now-lastFailureLogAt>=5000){lastFailureLogAt=now;android.util.Log.w(DIAG_TAG,"upload failed: "+reason+" captureAge="+age(lastCaptureAt)+" uploadAge="+age(lastUploadAt));}notice("Screen upload interrupted ("+reason+"); retrying.");pause(150);}}
 }catch(Exception e){notice("Connection failed. Check your code, server address and network; restart sharing.");main.post(this::stopSelf);}}
 void cameraUploads(){while(running&&camera){byte[] jpeg=cameraFeed==null?null:cameraFeed.latest.getAndSet(null);if(jpeg!=null)try{api.call(base()+"/camera","POST",jpeg,Collections.singletonMap("Content-Type","image/jpeg"));}catch(Exception e){if(revoked(e))return;}pause(700);}}
 void stopCamera(){camera=false;if(cameraFeed!=null)cameraFeed.close();notice("Camera off · other selected sharing remains active");if(!screen&&!mic&&!files)stopSelf();}
 String base(){return "/api/devices/"+id;}
 boolean revoked(Exception e){if(e instanceof Api.Failure&&((Api.Failure)e).code==401){Vault.forget(this);main.post(this::stopSelf);return true;}return false;}
 boolean canWakeDisplay(){
  KeyguardManager keyguard=getSystemService(KeyguardManager.class);
  return running&&projectionActive&&keyguard!=null&&!keyguard.isKeyguardLocked()&&!keyguard.isKeyguardSecure()
    &&getSharedPreferences("options",0).getBoolean("control",false)&&ControlService.current!=null;
 }
 void keepWakeConnection(){
  if(!canWakeDisplay())return;
  PowerManager power=getSystemService(PowerManager.class);
  if(power==null)return;
  wakeConnection=power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"ZDesk:approvedWakeConnection");
  try{wakeConnection.acquire();}catch(SecurityException denied){wakeConnection=null;}
 }
 String sleepingDisplaySession(){
  PowerManager power=getSystemService(PowerManager.class);
  return power!=null&&!power.isInteractive()&&canWakeDisplay()?displayWakeSession:"";
 }
 void pollDisplayWake() throws Exception{
  if(sleepingDisplaySession().isEmpty())return;
  long sentAt=SystemClock.elapsedRealtime();
  byte[] result=api.call(base()+"/wake","GET",null,Collections.singletonMap("X-Display-Wake-Session",displayWakeSession));
  if(result.length>0&&new JSONObject(new String(result,java.nio.charset.StandardCharsets.UTF_8)).optBoolean("wake")){
   main.post(()->{
    if(SystemClock.elapsedRealtime()-sentAt<4000&&!sleepingDisplaySession().isEmpty())wakeScreen();
   });
  }
 }
 @SuppressWarnings("deprecation")
 void wakeScreen(){
  PowerManager power=getSystemService(PowerManager.class);
  if(power==null||!power.isWakeLockLevelSupported(PowerManager.SCREEN_DIM_WAKE_LOCK))return;
  try{
   if(wakeDisplay==null){
    wakeDisplay=power.newWakeLock(PowerManager.SCREEN_DIM_WAKE_LOCK|PowerManager.ACQUIRE_CAUSES_WAKEUP|PowerManager.ON_AFTER_RELEASE,"ZDesk:approvedDisplayWake");
    wakeDisplay.setReferenceCounted(false);
   }
   wakeDisplay.acquire(1500);
  }catch(SecurityException denied){
   notice("Android denied display wake. Screen sharing is still active.");
  }
 }
 void commands(){while(running){
  if(!allowControl||!displayReady()){pause(80);continue;}
  try{JSONArray commands=new JSONArray(api.json(base()+"/commands?wait=8","GET",null));
   for(int i=0;i<commands.length();i++){JSONObject c=commands.getJSONObject(i);main.post(()->{ControlService service=ControlService.current;if(service!=null&&allowControl&&running&&projectionActive&&displayReady())service.execute(c);});}
   if(commands.length()==0)pause(30);
  }catch(Exception e){if(revoked(e))return;pause(150);}
 }}
 void checkRemoval(){while(running){try{
   pollDisplayWake();
  pollTextAlert();
  if(allowControl){String response=api.json(base()+"/removal","GET",null);
   if(!"null".equals(response.trim())){JSONObject job=new JSONObject(response);getSharedPreferences("options",0).edit().putString("removal_id",job.getString("id")).putLong("removal_time",System.currentTimeMillis()).apply();notice("Uninstall requested · tap to open ZDesk and review");}
  }
 }catch(Exception e){if(revoked(e))return;}pause(1000);}}
 long lastAlertPoll=0;
 void pollTextAlert(){
  if(!MainActivity.alertForeground||!MainActivity.alertOptIn||!displayReady()||SystemClock.elapsedRealtime()-lastAlertPoll<3000)return;
  lastAlertPoll=SystemClock.elapsedRealtime();
  NotificationManager manager=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
  if(!manager.areNotificationsEnabled()||(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED))return;
  manager.createNotificationChannel(new NotificationChannel("zdesk_text_alerts","Dashboard text alerts",NotificationManager.IMPORTANCE_DEFAULT));
  if(manager.getNotificationChannel("zdesk_text_alerts").getImportance()==NotificationManager.IMPORTANCE_NONE)return;
  try{
   String response=api.json(base()+"/alerts","GET",null);
   if("null".equals(response.trim())||!MainActivity.alertForeground||!MainActivity.alertOptIn||!displayReady())return;
   JSONObject item=new JSONObject(response);
   manager.notify(43,new Notification.Builder(this,"zdesk_text_alerts").setSmallIcon(R.drawable.zdesk_notification).setContentTitle(item.getString("title")).setContentText(item.getString("message")).setStyle(new Notification.BigTextStyle().bigText(item.getString("message"))).setVisibility(Notification.VISIBILITY_PRIVATE).setAutoCancel(true).build());
  }catch(Exception ignored){}
 }
 void microphone(){AudioRecord recorder=null;try{
  if(checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=android.content.pm.PackageManager.PERMISSION_GRANTED)throw new IOException("Microphone permission is off");
  int rate=24000,size=Math.max(9600,AudioRecord.getMinBufferSize(rate,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT));
  recorder=new AudioRecord(MediaRecorder.AudioSource.MIC,rate,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT,size*2);if(recorder.getState()!=AudioRecord.STATE_INITIALIZED)throw new IOException("Microphone is unavailable");recorder.startRecording();final AudioRecord source=recorder;
  Thread sender=new Thread(()->{while(running){try{byte[] b=audio.pollBatch(200);if(b!=null&&running)api.call(base()+"/audio","POST",b,audioHeaders());}catch(InterruptedException e){Thread.currentThread().interrupt();return;}catch(Exception e){if(revoked(e))return;notice("Microphone upload delayed; retrying.");pause(100);}}},"ZDesk microphone upload");sender.start();
  short[] mono=new short[4800];while(running){int count=0;while(running&&count<mono.length){int n=source.read(mono,count,mono.length-count);if(n<0)throw new IOException("Microphone capture failed");count+=n;}if(running)audio.offer(wav(mono,count));}
 }catch(Exception e){notice("Microphone unavailable. Check Android microphone permission and input.");try{api.json(base()+"/audio-status","POST",new JSONObject().put("state","error").put("message","Android microphone capture unavailable").put("level",0));}catch(Exception ignored){}}
 finally{audio.clear();if(recorder!=null){try{recorder.stop();}catch(Exception ignored){}recorder.release();}}}
 static Map<String,String> audioHeaders(){Map<String,String> h=new HashMap<>();h.put("Content-Type","audio/wav");h.put("X-Audio-Source","microphone");h.put("X-Audio-Level","0");return h;}
 static byte[] wav(short[] samples,int count){ByteBuffer b=ByteBuffer.allocate(44+count*4).order(ByteOrder.LITTLE_ENDIAN);b.put(new byte[]{'R','I','F','F'}).putInt(36+count*4).put(new byte[]{'W','A','V','E','f','m','t',' '}).putInt(16).putShort((short)1).putShort((short)2).putInt(24000).putInt(96000).putShort((short)4).putShort((short)16).put(new byte[]{'d','a','t','a'}).putInt(count*4);for(int i=0;i<count;i++)b.putShort(samples[i]).putShort(samples[i]);return b.array();}
 byte[] statusFrame(){Bitmap bitmap=Bitmap.createBitmap(800,450,Bitmap.Config.ARGB_8888);Canvas canvas=new Canvas(bitmap);canvas.drawColor(0xff152237);Paint paint=new Paint();paint.setColor(0xff51e2c0);paint.setTextSize(32);canvas.drawText("ZDesk Android companion",40,150,paint);paint.setTextSize(22);canvas.drawText("Camera / audio / selected files · screen not shared",40,230,paint);ByteArrayOutputStream out=new ByteArrayOutputStream();bitmap.compress(Bitmap.CompressFormat.JPEG,60,out);bitmap.recycle();return out.toByteArray();}
 void loadShares(){if(!files)return;try{JSONArray uris=new JSONArray(getSharedPreferences("options",0).getString("uris","[]"));for(int i=0;i<uris.length();i++){Uri uri=Uri.parse(uris.getString(i));try(Cursor cursor=getContentResolver().query(uri,null,null,null,null)){if(cursor!=null&&cursor.moveToFirst()){String name=cursor.getString(cursor.getColumnIndexOrThrow(OpenableColumns.DISPLAY_NAME));if(validName(name))shares.put(name,uri);}}}}catch(Exception ignored){}}
 static boolean validName(String name){return name!=null&&name.matches("[A-Za-z0-9][A-Za-z0-9._ -]{0,119}")&&!name.endsWith(".")&&!name.endsWith(" ")&&!name.matches("(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\\..*)?");}
 void exchange(){while(running){try{JSONArray published=new JSONArray();for(Map.Entry<String,Uri> entry:shares.entrySet()){long size=-1;try(Cursor cursor=getContentResolver().query(entry.getValue(),new String[]{OpenableColumns.SIZE},null,null,null)){if(cursor!=null&&cursor.moveToFirst())size=cursor.getLong(0);}if(size>=0&&size<=20*1024*1024)published.put(new JSONObject().put("name",entry.getKey()).put("size",size));}api.json(base()+"/shares","POST",published);JSONArray jobs=new JSONArray(api.json(base()+"/file-jobs","GET",null));for(int i=0;i<jobs.length()&&running;i++){JSONObject job=jobs.getJSONObject(i);String key=job.getString("id"),name=job.getString("name");if(finished.contains(key)||!validName(name)||!key.matches("[a-f0-9]{32}"))continue;
   if(job.getString("direction").equals("from-device")){Uri uri=shares.get(name);if(uri==null)continue;byte[] data;try(InputStream in=getContentResolver().openInputStream(uri)){data=Api.read(in,20*1024*1024);}api.call(base()+"/file-jobs/"+key,"PUT",data,null);}
   else{byte[] data=api.call(base()+"/file-jobs/"+key,"GET",null,null);java.io.File dir=new java.io.File(getExternalFilesDir(null),"Inbox");dir.mkdirs();java.io.File file=new java.io.File(dir,key.substring(0,8)+"-"+name);try(OutputStream out=new FileOutputStream(file)){out.write(data);}api.json(base()+"/file-jobs/"+key+"/ack","POST",new JSONObject().put("success",true));}finished.add(key);
  }}catch(Exception e){if(revoked(e))return;notice("File exchange interrupted; retrying.");}pause(3000);}}
 void pause(long ms){try{Thread.sleep(ms);}catch(InterruptedException e){Thread.currentThread().interrupt();}}
 public void onTimeout(int startId,int type){stopSelf();}
 public void onDestroy(){current=null;String previous=getSharedPreferences("options",0).getString("status","");String reason=previous.startsWith("Cannot start")||previous.startsWith("Connection failed")||previous.startsWith("Screen sharing ended")?"\n"+previous:"";getSharedPreferences("options",0).edit().putString("status","Stopped · camera, screen, microphone and remote control are off."+reason).apply();running=false;if(wakeConnection!=null&&wakeConnection.isHeld())wakeConnection.release();if(wakeDisplay!=null&&wakeDisplay.isHeld())wakeDisplay.release();camera=false;if(cameraFeed!=null)cameraFeed.close();active=false;projectionActive=false;allowControl=false;ControlService service=ControlService.current;if(service!=null)service.onInterrupt();if(display!=null)display.release();if(reader!=null)reader.close();if(projection!=null)projection.stop();if(captureThread!=null)captureThread.quitSafely();workers.shutdownNow();if(api!=null&&id!=null)new Thread(()->{try{api.call(base()+"/disconnect","POST",new byte[0],null);}catch(Exception ignored){}},"ZDesk disconnect").start();stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
}
