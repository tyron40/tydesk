package com.zdesk.companion;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.widget.*;
import java.io.*;

public class LocalRecordingActivity extends Activity {
    private MediaRecorder recorder;
    private File audioFile;
    private Uri videoUri;
    private TextView status;
    private Button audioButton, videoButton, saveButton;
    private boolean videoSelected;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(24,32,24,24);
        setContentView(layout);
        status = new TextView(this);
        status.setText("Local recordings only. Nothing is uploaded. Use the camera app's front/rear switch.");
        layout.addView(status);
        videoButton = button(layout,"Record camera video",this::video);
        audioButton = button(layout,"Start sound recording",()->{if(recorder==null)startAudio();else stopAudio();});
        saveButton = button(layout,"Save recording to chosen location",this::save);
        saveButton.setEnabled(false);
        button(layout,"Back",this::finish);
        if(state!=null){
            String path=state.getString("audio");
            if(path!=null)audioFile=new File(path);
            String uri=state.getString("video");
            if(uri!=null)videoUri=Uri.parse(uri);
            videoSelected=state.getBoolean("videoSelected");
            saveButton.setEnabled(videoSelected?videoUri!=null:audioFile!=null&&audioFile.isFile());
        }
    }
    @Override protected void onSaveInstanceState(Bundle state){
        super.onSaveInstanceState(state);
        if(audioFile!=null)state.putString("audio",audioFile.getAbsolutePath());
        if(videoUri!=null)state.putString("video",videoUri.toString());
        state.putBoolean("videoSelected",videoSelected);
    }
    private Button button(LinearLayout layout,String label,Runnable action){
        Button b=new Button(this);b.setText(label);b.setOnClickListener(v->action.run());layout.addView(b);return b;
    }
    private void video(){
        if(recorder!=null)return;
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{Manifest.permission.CAMERA},42);return;
        }
        try{startActivityForResult(new Intent(MediaStore.ACTION_VIDEO_CAPTURE).putExtra(MediaStore.EXTRA_DURATION_LIMIT,600),43);}
        catch(Exception e){status.setText("No compatible camera recorder available.");}
    }
    private void startAudio(){
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},41);return;
        }
        MediaRecorder next=null;
        File target=null;
        try{
            target=File.createTempFile("ZDesk-sound-",".m4a",getFilesDir());
            next=new MediaRecorder();
            next.setAudioSource(MediaRecorder.AudioSource.MIC);
            next.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            next.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            next.setOutputFile(target.getAbsolutePath());
            next.prepare();next.start();
            recorder=next;audioFile=target;videoSelected=false;
            audioButton.setText("Stop sound recording");videoButton.setEnabled(false);saveButton.setEnabled(false);
            status.setText("Recording sound locally. Tap Stop to finish.");
        }catch(Exception e){if(next!=null)next.release();if(target!=null)target.delete();status.setText("Could not start microphone recording.");}
    }
    private void stopAudio(){
        if(recorder==null)return;
        boolean ok=true;
        try{recorder.stop();}catch(RuntimeException e){ok=false;}
        finally{recorder.release();recorder=null;}
        if(!ok&&audioFile!=null){audioFile.delete();audioFile=null;}
        audioButton.setText("Start sound recording");videoButton.setEnabled(true);saveButton.setEnabled(ok);
        status.setText(ok?"Sound saved locally. Choose a destination.":"Recording was too short or interrupted.");
    }
    @Override protected void onPause(){stopAudio();super.onPause();}
    @Override public void onRequestPermissionsResult(int request,String[] permissions,int[] results){
        super.onRequestPermissionsResult(request,permissions,results);
        if(results.length==0||results[0]!=PackageManager.PERMISSION_GRANTED){status.setText("Permission not granted.");return;}
        if(request==41)startAudio();else if(request==42)video();
    }
    private void save(){
        if(recorder!=null)return;
        String type=videoSelected?getContentResolver().getType(videoUri):"audio/mp4";
        if(type==null)type="video/mp4";
        String extension=videoSelected?(type.equals("video/quicktime")?".mov":".mp4"):".m4a";
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(type).putExtra(Intent.EXTRA_TITLE,"ZDesk-"+System.currentTimeMillis()+extension),44);
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(result!=RESULT_OK||data==null||data.getData()==null)return;
        if(request==43){
            videoUri=data.getData();videoSelected=true;saveButton.setEnabled(true);
            status.setText("Video recorded. Choose a destination to save a copy.");
        }else if(request==44){
            try(InputStream in=videoSelected?getContentResolver().openInputStream(videoUri):new FileInputStream(audioFile);
                OutputStream out=getContentResolver().openOutputStream(data.getData())){
                if(in==null||out==null)throw new IOException("Storage unavailable");
                byte[] buffer=new byte[32768];int n;while((n=in.read(buffer))!=-1)out.write(buffer,0,n);
                status.setText("Recording saved to selected destination.");
            }catch(Exception e){status.setText("Could not save recording: "+e.getMessage());}
        }
    }
}
