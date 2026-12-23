package com.zdesk.companion;
import android.app.*;
import android.os.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.media.projection.*;
import android.net.Uri;
import android.provider.Settings;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.io.*;
public class MainActivity extends Activity {
 static volatile boolean alertForeground=false;
 static volatile boolean alertOptIn=false;
 EditText server,code;CheckBox screen,mic,control,files,camera,alerts;Spinner cameraFacing;boolean wasSharing=false;TextView status,pushStatus;String lastStatus="";Button start;java.io.File export;boolean reviewingRemoval=false;
 final Handler handler=new Handler(Looper.getMainLooper());
 public void onCreate(Bundle state){super.onCreate(state);getWindow().setStatusBarColor(0xff101b2b);ScrollView scroll=new ScrollView(this);LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(32,36,32,36);layout.setBackgroundColor(0xff101b2b);scroll.addView(layout);setContentView(scroll);int padding=Math.round(20*getResources().getDisplayMetrics().density);scroll.setOnApplyWindowInsetsListener((v,insets)->{int top=insets.getSystemWindowInsetTop(),bottom=insets.getSystemWindowInsetBottom();layout.setPadding(padding,padding+top,padding,padding+bottom);return insets;});
  label(layout,"ZDesk",32);label(layout,"ANDROID COMPANION · 1.8",12);label(layout,"Connect your phone. Stay in control.",21);
  label(layout,"Server address",14);server=new EditText(this);server.setSingleLine();server.setText(getPreferences(0).getString("server","https://zdesk-nnym.onrender.com"));layout.addView(server);
  label(layout,"Connection passcode or one-use code (blank to use saved pairing)",14);code=new EditText(this);code.setSingleLine();code.setInputType(129);layout.addView(code);
  button(layout,"Select all sharing features + phone alerts",()->selectAll(true));button(layout,"Clear all",()->selectAll(false));
  screen=option(layout,"Share screen · Android approval required each session",true);mic=option(layout,"Share microphone / surrounding sound",false);control=option(layout,"Allow remote taps, swipes and text",false);files=option(layout,"Exchange selected files · up to 20 MB",false);
  camera=option(layout,"Camera · share surroundings (remember selection)",getPreferences(0).getBoolean("camera",false));cameraFacing=new Spinner(this);cameraFacing.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"Rear camera","Front camera"}));cameraFacing.setSelection(getPreferences(0).getBoolean("camera_front",false)?1:0);layout.addView(cameraFacing);
  label(layout,"Camera sharing shows the selected camera to your paired dashboard with an active ZDesk notification. Use Stop camera or Stop sharing. Your camera selection is remembered for the next Start. Camera sharing starts only after you tap Start and approve required Android permissions.",14);
  button(layout,"Stop camera",()->{camera.setChecked(false);getPreferences(0).edit().putBoolean("camera",false).apply();startService(new Intent(this,ShareService.class).setAction("stop-camera"));});
  label(layout,"Microphone sharing can transmit surrounding conversations. Start shares only the options you select. Changes apply on the next Start. Closing this setup screen leaves an active sharing notification; use Stop to end access.",14);
  label(layout,"For remote control, enable ZDesk yourself in Android Accessibility settings. During an approved screen-sharing session the paired dashboard can tap, swipe, type and wake a sleeping display if Android has left it unlocked. You can disable it at any time.",14);
  button(layout,"Enable accessibility control",()->startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
  button(layout,"Select files to share",()->{Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);startActivityForResult(i,30);});
  start=button(layout,"Start sharing",this::begin);button(layout,"Stop sharing",()->{stopService(new Intent(this,ShareService.class));ShareService.allowControl=false;});
  button(layout,"Forget saved pairing",()->{stopService(new Intent(this,ShareService.class));PhoneAlerts.disable(this);Vault.forget(this);status.setText("Saved pairing removed. Revoke this device in the dashboard too.");});
  button(layout,"Save a received file",()->{java.io.File dir=new java.io.File(getExternalFilesDir(null),"Inbox");java.io.File[] incoming=dir.listFiles();if(incoming==null||incoming.length==0){status.setText("No received files yet.");return;}String[] names=new String[incoming.length];for(int j=0;j<names.length;j++)names[j]=incoming[j].getName();new AlertDialog.Builder(this).setTitle("Received files").setItems(names,(d,which)->{export=incoming[which];startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/octet-stream").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,export.getName()),31);}).show();});
  alertOptIn=false;
  label(layout,"Phone alerts · receive visible text messages from the ZDesk Backup dashboard without starting sharing.",16);
  alerts=option(layout,"Enable phone alerts on this saved connection",PhoneAlerts.enabled(this));
  alerts.setOnClickListener(v->{if(alerts.isChecked())enablePhoneAlerts();else PhoneAlerts.disable(this);});
  button(layout,"Enable phone alerts",this::enablePhoneAlerts);
  button(layout,"Disable phone alerts",()->{alerts.setChecked(false);PhoneAlerts.disable(this);});
  button(layout,"Open alert dashboard",()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(PhoneAlerts.SERVER))));
  pushStatus=label(layout,PhoneAlerts.status(this),14);
  button(layout,"Local video and sound recordings",()->{if(ShareService.active){status.setText("Stop sharing before recording locally.");return;}startActivity(new Intent(this,LocalRecordingActivity.class));});
  button(layout,"Open dashboard",()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://zdesk-nnym.onrender.com/"))));status=label(layout,"Ready · nothing is shared until Start and Android approval.",15);
 }
 TextView label(LinearLayout l,String text,int size){TextView v=new TextView(this);v.setText(text);v.setTextSize(size);v.setTextColor(0xffdcecf9);v.setPadding(0,12,0,14);l.addView(v);return v;}
 CheckBox option(LinearLayout l,String title,boolean checked){CheckBox c=new CheckBox(this);c.setText(title);c.setTextColor(0xffe9f6ff);c.setChecked(checked);l.addView(c);return c;}
 Button button(LinearLayout l,String title,Runnable action){Button b=new Button(this);b.setText(title);b.setOnClickListener(v->action.run());l.addView(b);return b;}
 void enablePhoneAlerts(){
  PhoneAlerts.channel(this);
  if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
   requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},24);return;
  }
  PhoneAlerts.enable(this,code.getText().toString().trim());
 }
 protected void onResume(){super.onResume();alertForeground=true;PhoneAlerts.refresh(this,null);handler.post(new Runnable(){public void run(){if(pushStatus!=null)pushStatus.setText(PhoneAlerts.status(MainActivity.this));reviewRemoval();wasSharing=ShareService.active;camera.setEnabled(!ShareService.active);cameraFacing.setEnabled(!ShareService.active);if(ShareService.active){camera.setChecked(ShareService.currentCamera());control.setChecked(getSharedPreferences("options",0).getBoolean("control",false));screen.setChecked(ShareService.projectionActive);mic.setChecked(getSharedPreferences("options",0).getBoolean("mic",false));files.setChecked(getSharedPreferences("options",0).getBoolean("files",false));}screen.setEnabled(!ShareService.active);mic.setEnabled(!ShareService.active);files.setEnabled(!ShareService.active);control.setEnabled(!ShareService.active);String serviceStatus=getSharedPreferences("options",0).getString("status","Ready · nothing is shared until Start and Android approval.");if(status!=null&&(ShareService.active||!serviceStatus.equals(lastStatus))){status.setText(serviceStatus);lastStatus=serviceStatus;}handler.postDelayed(this,1500);}});}
 protected void onPause(){alertForeground=false;handler.removeCallbacksAndMessages(null);super.onPause();}
 void reviewRemoval(){
  android.content.SharedPreferences options=getSharedPreferences("options",0);String requestId=options.getString("removal_id","");
  if(reviewingRemoval||requestId.isEmpty())return;
  if(System.currentTimeMillis()-options.getLong("removal_time",0)>120000){options.edit().remove("removal_id").apply();return;}
  reviewingRemoval=true;
  new AlertDialog.Builder(this).setTitle("Uninstall ZDesk?").setMessage("Your paired dashboard requested removal. Android will ask you to confirm uninstalling ZDesk. This ends sharing and removes saved pairing and files in this app's Inbox. Save received files before proceeding.").setCancelable(false)
   .setNegativeButton("Keep ZDesk",(d,w)->{options.edit().remove("removal_id").apply();reviewingRemoval=false;reportRemoval(requestId,"cancelled");})
   .setPositiveButton("Open uninstall",(d,w)->{
    options.edit().remove("removal_id").putBoolean("control",false).apply();reviewingRemoval=false;ShareService.allowControl=false;
    stopService(new Intent(this,ShareService.class));
    // Disable our own accessibility service before opening the system confirmation.
    if(ControlService.current!=null)ControlService.current.disableSelf();
    reportRemoval(requestId,"removal_started");
    try{startActivity(new Intent(Intent.ACTION_UNINSTALL_PACKAGE,Uri.parse("package:"+getPackageName())));}
    catch(Exception e){reportRemoval(requestId,"failed");status.setText("Open Android Settings > Apps > ZDesk > Uninstall to remove it.");}
   }).show();
 }
 void reportRemoval(String requestId,String state){new Thread(()->{try{String saved=Vault.load(this);if(saved==null)return;JSONObject enrollment=new JSONObject(saved);new Api(enrollment.getString("url"),enrollment.getString("token")).json("/api/devices/"+enrollment.getString("id")+"/removal","POST",new JSONObject().put("id",requestId).put("state",state));}catch(Exception ignored){}},"ZDesk removal status").start();}
 void selectAll(boolean selected){if(ShareService.active){status.setText("Stop the current session before changing sharing features.");return;}screen.setChecked(selected);mic.setChecked(selected);control.setChecked(selected);files.setChecked(selected);camera.setChecked(selected);alerts.setChecked(selected);if(selected){try{if(Vault.load(this)!=null&&code.getText().toString().trim().isEmpty())enablePhoneAlerts();else PhoneAlerts.status(this,"Phone alerts selected. After pairing, tap Enable phone alerts to finish registration.");}catch(Exception e){PhoneAlerts.status(this,"Open phone alerts after pairing to finish registration.");}}else PhoneAlerts.disable(this);status.setText(selected?"All sharing features selected. Start sharing requests required Android permissions; control also needs Accessibility enabled.":"Sharing selections cleared. Nothing starts until you choose options and tap Start.");}
 void begin(){if(ShareService.active){status.setText("Already sharing. Stop the current session before starting another.");return;}if(control.isChecked()&&ControlService.current==null){status.setText("Enable ZDesk accessibility control first, or uncheck control for view-only sharing.");return;}try{new Api(server.getText().toString().trim(),null);}catch(Exception e){status.setText(e.getMessage());return;}if(!screen.isChecked()&&!mic.isChecked()&&!files.isChecked()&&!camera.isChecked()){status.setText("Choose at least one sharing option.");return;}if(camera.isChecked()&&checkSelfPermission(android.Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{android.Manifest.permission.CAMERA},22);return;}if(mic.isChecked()&&checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO},20);return;}if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},21);return;}approveScreen();}
 public void onRequestPermissionsResult(int request,String[] permissions,int[] results){super.onRequestPermissionsResult(request,permissions,results);if(request==24){if(results.length>0&&results[0]==PackageManager.PERMISSION_GRANTED)enablePhoneAlerts();else PhoneAlerts.status(this,"Phone alerts off · permission not granted.");return;}if(request==21&&camera.isChecked()&&(results.length==0||results[0]!=PackageManager.PERMISSION_GRANTED)){status.setText("Allow ZDesk notifications in Android Settings before sharing a camera, so its Stop control stays visible.");return;}if(request==22){if(results.length==0||results[0]!=PackageManager.PERMISSION_GRANTED){status.setText("Camera permission was not granted. Uncheck Camera to continue without it.");return;}begin();return;}if(request==20&&(results.length==0||results[0]!=PackageManager.PERMISSION_GRANTED)){status.setText("Microphone permission was not granted. Uncheck Microphone to continue without it.");return;}if(request==20){begin();return;}approveScreen();}
 void approveScreen(){if(screen.isChecked()){MediaProjectionManager m=(MediaProjectionManager)getSystemService(MEDIA_PROJECTION_SERVICE);Intent capture=Build.VERSION.SDK_INT>=34?m.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay()):m.createScreenCaptureIntent();startActivityForResult(capture,10);}else launch(0,null);}
 void launch(int result,Intent data){getPreferences(0).edit().putString("server",server.getText().toString().trim()).putBoolean("camera",camera.isChecked()).putBoolean("camera_front",cameraFacing.getSelectedItemPosition()==1).apply();getSharedPreferences("options",0).edit().putBoolean("control",control.isChecked()).putBoolean("files",files.isChecked()).putBoolean("mic",mic.isChecked()).apply();Intent service=new Intent(this,ShareService.class).putExtra("url",server.getText().toString().trim()).putExtra("code",code.getText().toString().trim()).putExtra("camera",camera.isChecked()).putExtra("camera_front",cameraFacing.getSelectedItemPosition()==1).putExtra("camera_rotation",getWindowManager().getDefaultDisplay().getRotation()*90).putExtra("screen",screen.isChecked()).putExtra("mic",mic.isChecked()).putExtra("result",result).putExtra("data",data);code.setText("");startForegroundService(service);status.setText("Starting… See the persistent ZDesk notification for status and Stop.");}
 protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(result!=RESULT_OK||data==null){if(request==10)status.setText("Screen permission cancelled. Nothing was started.");return;}if(request==10){launch(result,data);return;}if(request==30){JSONArray uris=new JSONArray();int count=data.getClipData()==null?1:data.getClipData().getItemCount();for(int i=0;i<Math.min(200,count);i++){Uri uri=data.getClipData()==null?data.getData():data.getClipData().getItemAt(i).getUri();try{getContentResolver().takePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION);uris.put(uri.toString());}catch(Exception ignored){}}getSharedPreferences("options",0).edit().putString("uris",uris.toString()).apply();status.setText(uris.length()+" files selected. Restart sharing if already connected.");}if(request==31&&export!=null){try(InputStream in=new FileInputStream(export);OutputStream out=getContentResolver().openOutputStream(data.getData())){byte[] b=new byte[16384];int n;while((n=in.read(b))!=-1)out.write(b,0,n);status.setText("File saved.");}catch(Exception e){status.setText("Could not save file: "+e.getMessage());}}}
}
