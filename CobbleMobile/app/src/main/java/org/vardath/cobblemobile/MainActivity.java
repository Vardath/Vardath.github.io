package org.vardath.cobblemobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.*;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

public final class MainActivity extends Activity {
    private EditText endpoint,pin,code,prompt,desktop;
    private TextView status,transcript; private ScrollView scroll; private LinearLayout pairingPanel;
    private final ExecutorService network=Executors.newSingleThreadExecutor();
    private volatile SecureClient client;
    private volatile boolean busy=false;
    private volatile String activeProject="",activeThread=""; private TextView scopeLabel; private Long olderBefore; private volatile boolean browsingOlder=false;
    private CheckBox workMode; private final android.os.Handler poll=new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable refreshTask=new Runnable(){public void run(){ if(client!=null&&!busy&&!browsingOlder){busy=true;network.execute(()->{try{displayCurrent(client);}catch(Exception e){report("Connection interrupted; refresh to reconnect.");}finally{busy=false;}});}poll.postDelayed(this,5000);}};
    private android.content.SharedPreferences prefs;
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        prefs=getSharedPreferences("paired",MODE_PRIVATE);
        activeProject=prefs.getString("shared_project",""); activeThread=prefs.getString("shared_thread","");
        LinearLayout layout=new LinearLayout(this); layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(18,18,18,18);
        TextView title=new TextView(this);title.setText("Cobble Mobile App");title.setTextSize(24);layout.addView(title);
        status=new TextView(this); status.setText("Pair with your desktop over a trusted LAN or VPN.");layout.addView(status);
        endpoint=field("Desktop HTTPS address, e.g. https://192.168.1.20:8768",prefs.getString("endpoint",""));
        pin=field("Desktop certificate SHA-256 fingerprint",prefs.getString("pin",""));
        code=field("One-time code shown on Cobble desktop","");code.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pairingPanel=new LinearLayout(this);pairingPanel.setOrientation(LinearLayout.VERTICAL); layout.addView(pairingPanel);
        pairingPanel.addView(endpoint);pairingPanel.addView(pin);pairingPanel.addView(code);
        Button pair=button("Pair / reconnect");pairingPanel.addView(pair);
        Button settings=button("Show / hide pairing settings");layout.addView(settings);
        settings.setOnClickListener(v->pairingPanel.setVisibility(pairingPanel.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE));
        pair.setOnClickListener(v->connect(true));
        scopeLabel=new TextView(this);scopeLabel.setText(prefs.getString("shared_label","Separate mobile chat"));layout.addView(scopeLabel);
        LinearLayout scopeButtons=new LinearLayout(this);layout.addView(scopeButtons);
        Button shared=button("Desktop chats");scopeButtons.addView(shared,new LinearLayout.LayoutParams(0,-2,1));shared.setOnClickListener(v->chooseProjects());
        Button older=button("Older messages");scopeButtons.addView(older,new LinearLayout.LayoutParams(0,-2,1));older.setOnClickListener(v->loadOlder());
        Button refresh=button("Refresh saved conversation");layout.addView(refresh);refresh.setOnClickListener(v->{browsingOlder=false;connect(false);});
        desktop=field("Windows remote PC address",prefs.getString("rdp",""));layout.addView(desktop);
        Button view=button("Desktop view");layout.addView(view);view.setOnClickListener(v->desktopView());
        transcript=new TextView(this);transcript.setTextIsSelectable(true);
        scroll=new ScrollView(this);scroll.addView(transcript);layout.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        prompt=field("Message to receptionist","");layout.addView(prompt);
        workMode=new CheckBox(this);workMode.setText("Request team work (otherwise chat)");layout.addView(workMode);
        Button send=button("Send / retry unsent request");layout.addView(send);send.setOnClickListener(v->send());
        poll.postDelayed(refreshTask,5000);
        setContentView(layout);
        if(!prefs.getString("endpoint","").isEmpty())connect(false);
    }
    private EditText field(String hint,String value){EditText e=new EditText(this);e.setHint(hint);e.setText(value);e.setSingleLine(true);return e;}
    private Button button(String label){Button b=new Button(this);b.setText(label);return b;}
    private void report(String text){runOnUiThread(()->status.setText(text));}
    private void connect(boolean pairing){
        if(busy)return;busy=true;
        final String url=endpoint.getText().toString().trim(), thumb=pin.getText().toString().trim(), secret=code.getText().toString();
        String prior=prefs.getString("endpoint",""),priorPin=prefs.getString("pin","");
        final boolean newHost=!prior.isEmpty()&&(!url.equals(prior)||!thumb.equalsIgnoreCase(priorPin));
        if(newHost&&(!prefs.getString("unsent_id","").isEmpty()||!prefs.getString("scope_op_id","").isEmpty())){
            busy=false;report("Resolve the saved request on its original desktop before pairing a different PC.");return;
        }
        code.setText("");
        network.execute(()->{try{
            SecureClient next=new SecureClient(url,thumb);
            if(pairing&&!secret.isEmpty())next.pair(secret);
            next.history();client=next;
            if(newHost){activeProject="";activeThread="";prefs.edit().remove("shared_project").remove("shared_thread").remove("shared_label").apply();runOnUiThread(()->scopeLabel.setText("Separate mobile chat"));}
            prefs.edit().putString("endpoint",url).putString("pin",thumb).apply();
            runOnUiThread(()->pairingPanel.setVisibility(View.GONE));
            try{displayCurrent(next);report("Paired and connected");}
            catch(Exception scopeError){report("Connected; selected conversation unavailable. Choose a desktop project / chat.");}
        }catch(Exception e){client=null;report("Connection failed: "+e.getMessage());}finally{busy=false;}});
    }
    private void send(){
        if(busy)return;
        String stored=prefs.getString("unsent_id","");
        final String message,id,kind,project,thread;
        if(!stored.isEmpty()){
            id=stored;message=prefs.getString("unsent_message","");kind=prefs.getString("unsent_kind","chat");
            project=prefs.getString("unsent_project","");thread=prefs.getString("unsent_thread","");
        }else{
            message=prompt.getText().toString().trim();if(message.isEmpty())return;
            if(message.length()>3200){status.setText("Message is too long.");return;}
            id=java.util.UUID.randomUUID().toString().replace("-","");
            kind=workMode.isChecked()?"work":"chat";project=activeProject;thread=activeThread;
            if(!prefs.edit().putString("unsent_id",id).putString("unsent_message",message).putString("unsent_kind",kind).putString("unsent_project",project).putString("unsent_thread",thread).commit()){
                status.setText("Could not save message locally.");return;
            }
            prompt.setText("");
        }
        browsingOlder=false;busy=true;report("Submitting request…");
        network.execute(()->{try{
            if(client==null)throw new IllegalStateException("Connect first");
            JSONObject result=project.isEmpty()?client.chat(message,id,kind):client.sharedSubmit(project,thread,message,id,kind);
            if(!result.getBoolean("accepted")||!id.equals(result.getString("request_id")))throw new SecurityException("Request receipt mismatch");
            prefs.edit().remove("unsent_id").remove("unsent_message").remove("unsent_kind").remove("unsent_project").remove("unsent_thread").commit();
            displayCurrent(client);report("Request saved on desktop; waiting for Cobble.");
        }catch(Exception e){report("Request not confirmed; press send/retry: "+e.getMessage());}finally{busy=false;}});
    }
    private void displayCurrent(SecureClient session)throws Exception{
        String project=activeProject,thread=activeThread;
        if(project.isEmpty()){display(session.history());return;}
        JSONObject result=session.sharedHistory(project,thread,null);
        if(project.equals(activeProject)&&thread.equals(activeThread))showShared(result,false);
    }
    private void showShared(JSONObject result,boolean prepend)throws JSONException{
        JSONArray rows=result.getJSONArray("exchanges");StringBuilder text=new StringBuilder();
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);
            text.append("user [").append(r.getString("state")).append("]: ").append(r.getString("prompt")).append("\n\n");
            if(!r.getString("response").isEmpty())text.append("assistant: ").append(r.getString("response")).append("\n\n");
            if(r.optBoolean("truncated"))text.append("[Full original exchange remains on desktop.]\n\n");
        }
        Long before=result.isNull("before")?null:result.getLong("before");
        runOnUiThread(()->{olderBefore=before;
            if(prepend){transcript.setText(text.toString()+transcript.getText());scroll.scrollTo(0,0);}
            else{transcript.setText(text);scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));}
        });
    }
    private void loadOlder(){
        if(client==null||busy||activeProject.isEmpty()||olderBefore==null){report("No older shared page available.");return;}
        String project=activeProject,thread=activeThread;Long before=olderBefore;browsingOlder=true;busy=true;
        network.execute(()->{try{JSONObject page=client.sharedHistory(project,thread,before);
            if(project.equals(activeProject)&&thread.equals(activeThread))showShared(page,true);
        }catch(Exception e){report("Could not read older messages: "+e.getMessage());}finally{busy=false;}});
    }
    private void chooseProjects(){
        if(client==null||busy){report("Connect first.");return;}
        if(!prefs.getString("unsent_id","").isEmpty()){report("Retry the unsent message in its original conversation first.");return;}
        if(!prefs.getString("scope_op_id","").isEmpty()){resumeScopeOperation();return;}
        busy=true;network.execute(()->{try{
            JSONArray projects=client.projects().getJSONArray("projects");String[] labels=new String[projects.length()+1];
            labels[0]="Separate mobile chat";
            for(int i=0;i<projects.length();i++){JSONObject p=projects.getJSONObject(i);labels[i+1]=p.getString("title")+" ("+p.getString("id").substring(0,6)+")";}
            runOnUiThread(()->new AlertDialog.Builder(this).setTitle("Choose authorised project")
                    .setItems(labels,(d,which)->{if(which==0){selectShared("","","Separate mobile chat");return;}
                        try{JSONObject p=projects.getJSONObject(which-1);chooseThreads(p.getString("id"),p.getString("title"));}
                        catch(Exception e){report("Could not select project.");}}).setNegativeButton("Cancel",null).show());
        }catch(Exception e){report("Project list unavailable: "+e.getMessage());}finally{busy=false;}});
    }
    private void chooseThreads(String project,String title){
        if(busy)return;busy=true;network.execute(()->{try{
            JSONArray threads=client.threads(project).getJSONArray("threads");String[] labels=new String[threads.length()+1];
            labels[0]="+ New chat";
            for(int i=0;i<threads.length();i++){JSONObject t=threads.getJSONObject(i);labels[i+1]=t.getString("title")+(t.getBoolean("closed")?" [closed]":"");}
            runOnUiThread(()->new AlertDialog.Builder(this).setTitle(title+" — saved chats")
                .setItems(labels,(d,which)->{if(which==0){
                    EditText name=new EditText(this);name.setText("New chat");
                    new AlertDialog.Builder(this).setTitle("Create shared chat").setView(name).setPositiveButton("Create",(x,y)->beginScopeOperation(project,"",name.getText().toString(),"create",title)).setNegativeButton("Cancel",null).show();return;}
                    try{JSONObject t=threads.getJSONObject(which-1);String id=t.getString("id"),label=title+" / "+t.getString("title");
                        if(t.getBoolean("closed"))new AlertDialog.Builder(this).setTitle("Reopen this conversation?")
                            .setPositiveButton("Reopen",(x,y)->beginScopeOperation(project,id,"","reopen",label))
                            .setNegativeButton("Cancel",null).show();
                        else selectShared(project,id,label);
                    }catch(Exception e){report("Could not select conversation.");}
                }).setNegativeButton("Cancel",null).show());
        }catch(Exception e){report("Conversation list unavailable: "+e.getMessage());}finally{busy=false;}});
    }
    private void selectShared(String project,String thread,String label){
        activeProject=project;activeThread=thread;olderBefore=null;browsingOlder=false;
        prefs.edit().putString("shared_project",project).putString("shared_thread",thread).putString("shared_label",label).commit();
        scopeLabel.setText(label);transcript.setText("");report("Selected: "+label);
        busy=true;network.execute(()->{try{displayCurrent(client);}catch(Exception e){report("Selected conversation unavailable: "+e.getMessage());}finally{busy=false;}});
    }
    private void beginScopeOperation(String project,String thread,String prompt,String kind,String label){
        if(busy||!prefs.getString("scope_op_id","").isEmpty())return;
        String id=java.util.UUID.randomUUID().toString().replace("-","");
        if(!prefs.edit().putString("scope_op_id",id).putString("scope_op_project",project).putString("scope_op_thread",thread)
                .putString("scope_op_prompt",prompt).putString("scope_op_kind",kind).putString("scope_op_label",label).commit()){
            report("Could not save operation.");return;}
        resumeScopeOperation();
    }
    private void resumeScopeOperation(){
        if(busy||client==null)return;busy=true;
        String id=prefs.getString("scope_op_id",""),project=prefs.getString("scope_op_project",""),thread=prefs.getString("scope_op_thread","");
        String prompt=prefs.getString("scope_op_prompt",""),kind=prefs.getString("scope_op_kind",""),label=prefs.getString("scope_op_label","");
        network.execute(()->{try{
            JSONObject receipt=client.sharedSubmit(project,thread,prompt,id,kind);
            if(!receipt.getBoolean("accepted")||!id.equals(receipt.getString("request_id")))throw new SecurityException("Shared operation receipt mismatch");
            long end=android.os.SystemClock.elapsedRealtime()+15000;JSONObject result=null;
            while(android.os.SystemClock.elapsedRealtime()<end){
                result=client.sharedResult(project,id);if(!result.getString("state").equals("pending"))break;
                Thread.sleep(500);
            }
            if(result==null||result.getString("state").equals("pending"))throw new IllegalStateException("Operation saved; choose desktop project / chat again to resume.");
            prefs.edit().remove("scope_op_id").remove("scope_op_project").remove("scope_op_thread").remove("scope_op_prompt").remove("scope_op_kind").remove("scope_op_label").commit();
            if(!result.getString("state").equals("accepted"))throw new IllegalStateException("Conversation operation failed.");
            String selected=result.getString("conversation");String finalLabel=kind.equals("create")?label+" / "+prompt:label;
            runOnUiThread(()->selectShared(project,selected,finalLabel));
        }catch(Exception e){report("Conversation operation: "+e.getMessage());}finally{busy=false;}});
    }
    private void display(JSONObject data)throws JSONException{
        JSONArray rows=data.getJSONArray("messages");StringBuilder text=new StringBuilder();
        for(int i=0;i<rows.length();i++){JSONObject r=rows.getJSONObject(i);text.append(r.getString("role")).append(" [").append(r.optString("state","")).append("]: ").append(r.getString("content")).append("\n\n");}
        runOnUiThread(()->{transcript.setText(text);scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));});
    }
    private void desktopView(){
        String host=desktop.getText().toString().trim();
        // Only a simple owner-selected PC host and optional port; no injected RDP attributes or credentials.
        if(!host.matches("[A-Za-z0-9][A-Za-z0-9.-]{0,252}(:[0-9]{1,5})?")){status.setText("Enter a PC hostname or IPv4 address.");return;}
        if(host.contains(":")){int port=Integer.parseInt(host.substring(host.lastIndexOf(':')+1));if(port<1||port>65535){status.setText("Invalid PC port");return;}}
        prefs.edit().putString("rdp",host).apply();
        Intent intent=new Intent(Intent.ACTION_VIEW,Uri.parse("rdp://full%20address=s:"+host+"&authentication%20level=i:1"));
        intent.setPackage("com.microsoft.rdc.androidx");
        try{startActivity(intent);}catch(ActivityNotFoundException e){status.setText("Install Microsoft's Windows App for Android, then set up your Windows PC connection. Keyboard toggle is in its connection bar.");}
    }
    @Override protected void onDestroy(){poll.removeCallbacks(refreshTask);network.shutdownNow();super.onDestroy();}
}
