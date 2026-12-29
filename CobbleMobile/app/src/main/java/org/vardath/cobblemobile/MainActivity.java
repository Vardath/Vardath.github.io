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
    // Polling is read-only and may be slow. It must not take the foreground
    // busy flag: a user tap is accepted and queued behind the ongoing read.
    // Only the main thread owns these poll lifecycle flags.
    private boolean pollInFlight=false, resumed=false;
    private final Runnable refreshTask=new Runnable(){public void run(){
        if(!resumed||isFinishing()||isDestroyed())return;
        if(client!=null&&!busy&&!browsingOlder&&!pollInFlight){
            final SecureClient session=client;
            final String project=activeProject,thread=activeThread;
            pollInFlight=true;
            network.execute(()->{
                try{displayScope(session,project,thread);}
                catch(Exception e){runOnUiThread(()->{
                    if(resumed&&!busy&&scopeCurrent(session,project,thread))
                        status.setText("Connection interrupted; refresh to reconnect.");
                });}
                finally{runOnUiThread(()->pollInFlight=false);}
            });
        }
        poll.postDelayed(this,5000);
    }};
    private boolean scopeCurrent(SecureClient session,String project,String thread){
        return !isFinishing()&&!isDestroyed()&&client==session&&project.equals(activeProject)&&thread.equals(activeThread);
    }
    private android.content.SharedPreferences prefs;
    private static final int PICK_FILES=413;
    private MobileFiles mobileFiles; private TextView attachmentLabel;
    private JSONArray pendingFiles=new JSONArray();
    // Transient Android share grant, not persisted or copied until the owner
    // chooses a specific shared chat and confirms the destination.
    private java.util.ArrayList<Uri> deferredShare;
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        prefs=getSharedPreferences("paired",MODE_PRIVATE);
        mobileFiles=new MobileFiles(this);
        try{pendingFiles=mobileFiles.load(prefs);mobileFiles.cleanupOrphans(pendingFiles);}catch(JSONException e){pendingFiles=new JSONArray();}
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
        Button older=button("Older");scopeButtons.addView(older,new LinearLayout.LayoutParams(0,-2,1));older.setOnClickListener(v->loadOlder());
        Button jobs=button("Work");scopeButtons.addView(jobs,new LinearLayout.LayoutParams(0,-2,1));jobs.setOnClickListener(v->openWorkProgress());
        Button refresh=button("Refresh saved conversation");layout.addView(refresh);refresh.setOnClickListener(v->{browsingOlder=false;connect(false);});
        desktop=field("Windows remote PC address",prefs.getString("rdp",""));layout.addView(desktop);
        Button view=button("Desktop view");layout.addView(view);view.setOnClickListener(v->desktopView());
        transcript=new TextView(this);transcript.setTextIsSelectable(true);
        scroll=new ScrollView(this);scroll.addView(transcript);layout.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        prompt=field("Message to receptionist","");layout.addView(prompt);
        attachmentLabel=new TextView(this);layout.addView(attachmentLabel);renderAttachments();
        LinearLayout attachments=new LinearLayout(this);layout.addView(attachments);
        Button attach=button("Attach photos / files");attachments.addView(attach,new LinearLayout.LayoutParams(0,-2,1));
        attach.setOnClickListener(v->pickFiles());
        Button clear=button("Clear files");attachments.addView(clear,new LinearLayout.LayoutParams(0,-2,1));
        clear.setOnClickListener(v->clearFiles());
        workMode=new CheckBox(this);workMode.setText("Request team work (otherwise chat)");layout.addView(workMode);
        Button send=button("Send / retry unsent request");layout.addView(send);send.setOnClickListener(v->send());
        setContentView(layout);
        if(!prefs.getString("endpoint","").isEmpty())connect(false);
        handleShare(getIntent());
    }
    private void renderAttachments(){
        StringBuilder description=new StringBuilder();
        for(int i=0;i<pendingFiles.length();i++)try{
            JSONObject f=pendingFiles.getJSONObject(i);if(i>0)description.append(", ");
            description.append(f.getString("name"));
        }catch(JSONException ignored){}
        attachmentLabel.setText(pendingFiles.length()==0?(deferredShare==null?"No files attached":"Shared files awaiting conversation selection"):"Files: "+description);
    }
    private boolean canAttach(){
        if(activeProject.isEmpty()||activeThread.isEmpty()){
            report("Choose an authorised saved desktop conversation before attaching files.");return false;
        }
        if(!prefs.getString("unsent_id","").isEmpty()||!prefs.getString("scope_op_id","").isEmpty()){
            report("Resolve the pending conversation request first.");return false;
        }
        return true;
    }
    private void pickFiles(){
        if(busy||!canAttach())return;
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivityForResult(i,PICK_FILES);
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request==PICK_FILES&&result==RESULT_OK&&data!=null){
            java.util.ArrayList<Uri> uris=new java.util.ArrayList<>();
            ClipData clip=data.getClipData();if(clip!=null){
                for(int i=0;i<clip.getItemCount();i++)uris.add(clip.getItemAt(i).getUri());
            }else if(data.getData()!=null)uris.add(data.getData());
            confirmFiles(uris);
        }
    }
    @Override protected void onNewIntent(Intent intent){super.onNewIntent(intent);setIntent(intent);handleShare(intent);}
    @SuppressWarnings("deprecation")
    private void handleShare(Intent intent){
        if(intent==null)return;String action=intent.getAction();
        java.util.ArrayList<Uri> uris=new java.util.ArrayList<>();
        if(Intent.ACTION_SEND.equals(action)){
            Object item=intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if(item instanceof Uri)uris.add((Uri)item);
        }else if(Intent.ACTION_SEND_MULTIPLE.equals(action)){
            java.util.ArrayList<?> items=intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if(items!=null)for(Object item:items)if(item instanceof Uri)uris.add((Uri)item);
        }else return;
        // Never import again when this Activity is recreated.
        setIntent(new Intent(Intent.ACTION_MAIN));
        if(uris.isEmpty())return;
        if(uris.size()>MobileFiles.COUNT){report("Choose at most eight files.");return;}
        if(activeProject.isEmpty()||activeThread.isEmpty()){
            deferredShare=uris;renderAttachments();
            report("Shared files awaiting destination. Connect, then choose Desktop chats. Nothing has been copied or sent.");
            if(client!=null&&!busy)chooseProjects();
        }else confirmFiles(uris);
    }
    private void confirmFiles(java.util.ArrayList<Uri> uris){
        if(uris.isEmpty())return;if(!canAttach())return;
        if(uris.size()+pendingFiles.length()>MobileFiles.COUNT){report("Choose at most eight files.");return;}
        final String project=activeProject,thread=activeThread;
        new AlertDialog.Builder(this).setTitle("Attach "+uris.size()+" file(s)?")
            .setMessage("Conversation: "+scopeLabel.getText()+"\nFiles are copied privately on this phone, and sent to Cobble only when you press Send.")
            .setPositiveButton("Attach",(d,w)->{deferredShare=null;renderAttachments();stageFiles(uris,project,thread);})
            .setNegativeButton("Cancel",(d,w)->{deferredShare=null;renderAttachments();}).show();
    }
    private void stageFiles(java.util.ArrayList<Uri> uris,String project,String thread){
        if(busy||!canAttach()||!project.equals(activeProject)||!thread.equals(activeThread)){
            report("Conversation or connection changed; select the files again.");return;
        }
        if(uris.size()+pendingFiles.length()>MobileFiles.COUNT)return;
        busy=true;report("Copying selected files privately…");
        network.execute(()->{
            JSONArray added=new JSONArray();
            try{
                JSONArray all=new JSONArray(pendingFiles.toString());int total=0;
                for(int i=0;i<all.length();i++)total+=all.getJSONObject(i).getInt("size");
                for(Uri uri:uris){JSONObject file=mobileFiles.copy(uri,MobileFiles.TOTAL-total);
                    total+=file.getInt("size");all.put(file);added.put(file);}
                if(!prefs.edit().putString("pending_files",all.toString()).putString("file_project",project)
                    .putString("file_thread",thread).commit())throw new java.io.IOException("Could not save attachment selection");
                runOnUiThread(()->{pendingFiles=all;renderAttachments();report("Files attached. Write a message and press Send.");busy=false;});
            }catch(Exception e){mobileFiles.remove(added);report("Could not attach files: "+e.getMessage());busy=false;}
        });
    }
    private void clearFiles(){
        if(busy||!prefs.getString("unsent_id","").isEmpty())return;
        deferredShare=null;JSONArray old=pendingFiles;
        if(prefs.edit().remove("pending_files").remove("file_project").remove("file_thread").commit()){
            pendingFiles=new JSONArray();mobileFiles.remove(old);renderAttachments();
        }
    }
    private EditText field(String hint,String value){EditText e=new EditText(this);e.setHint(hint);e.setText(value);e.setSingleLine(true);return e;}
    private Button button(String label){Button b=new Button(this);b.setText(label);return b;}
    private void report(String text){runOnUiThread(()->status.setText(text));}
    private void connect(boolean pairing){
        if(busy)return;busy=true;
        final String url=endpoint.getText().toString().trim(), thumb=pin.getText().toString().trim(), secret=code.getText().toString();
        String prior=prefs.getString("endpoint",""),priorPin=prefs.getString("pin","");
        final boolean newHost=!prior.isEmpty()&&(!url.equals(prior)||!thumb.equalsIgnoreCase(priorPin));
        if(newHost&&(!prefs.getString("unsent_id","").isEmpty()||!prefs.getString("scope_op_id","").isEmpty()||pendingFiles.length()>0)){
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
            try{displayCurrent(next);report("Paired and connected");
                runOnUiThread(()->{if(deferredShare!=null&&activeProject.isEmpty())report("Connected. Choose Desktop chats to select the shared file destination.");});}
            catch(Exception scopeError){report("Connected; selected conversation unavailable. Choose a desktop project / chat.");}
        }catch(Exception e){client=null;report("Connection failed: "+e.getMessage());}finally{busy=false;}});
    }
    private void send(){
        if(busy)return;
        String stored=prefs.getString("unsent_id","");
        final JSONArray selectedFiles=pendingFiles;
        if(selectedFiles.length()>0&&(!prefs.getString("file_project","").equals(activeProject)||!prefs.getString("file_thread","").equals(activeThread))){report("Files belong to a different conversation.");return;}
        if(selectedFiles.length()>0&&stored.isEmpty()&&workMode.isChecked()){report("Send attachments as chat first. Work still uses the normal desktop plan and approval workflow.");return;}
        final String message,id,kind,project,thread;
        if(!stored.isEmpty()){
            id=stored;message=prefs.getString("unsent_message","");kind=prefs.getString("unsent_kind","chat");
            project=prefs.getString("unsent_project","");thread=prefs.getString("unsent_thread","");
        }else{
            String entered=prompt.getText().toString().trim();
            message=entered.isEmpty()&&selectedFiles.length()>0?"Please examine these attachments.":entered;
            if(message.isEmpty())return;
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
            JSONObject result;
            if(selectedFiles.length()>0){
                if(project.isEmpty()||!kind.equals("chat"))throw new SecurityException("File conversation scope changed");
                JSONArray ids=new JSONArray();
                for(int i=0;i<selectedFiles.length();i++){
                    JSONObject file=selectedFiles.getJSONObject(i);
                    JSONObject receipt=client.upload(project,thread,file,mobileFiles.read(file));
                    if(!receipt.getString("file_id").equals(file.getString("id"))||
                        !receipt.getString("digest").equals(file.getString("digest"))||
                        receipt.getInt("size")!=file.getInt("size"))throw new SecurityException("File receipt mismatch");
                    ids.put(file.getString("id"));
                }
                result=client.sharedSubmitFiles(project,thread,message,id,ids);
            }else result=project.isEmpty()?client.chat(message,id,kind):client.sharedSubmit(project,thread,message,id,kind);
            if(!result.getBoolean("accepted")||!id.equals(result.getString("request_id")))throw new SecurityException("Request receipt mismatch");
            if(!prefs.edit().remove("unsent_id").remove("unsent_message").remove("unsent_kind").remove("unsent_project").remove("unsent_thread")
                .remove("pending_files").remove("file_project").remove("file_thread").commit())throw new java.io.IOException("Could not save receipt; safe to retry");
            mobileFiles.remove(selectedFiles);
            runOnUiThread(()->{pendingFiles=new JSONArray();renderAttachments();});
            displayCurrent(client);report("Request saved on desktop; waiting for Cobble.");
        }catch(Exception e){report("Request not confirmed; press send/retry: "+e.getMessage());}finally{busy=false;}});
    }
    private void displayCurrent(SecureClient session)throws Exception{
        displayScope(session,activeProject,activeThread);
    }
    private void displayScope(SecureClient session,String project,String thread)throws Exception{
        if(project.isEmpty()){display(session.history(),session,project,thread);return;}
        JSONObject result=session.sharedHistory(project,thread,null);
        if(scopeCurrent(session,project,thread))showShared(result,false,session,project,thread);
    }
    private void showShared(JSONObject result,boolean prepend,SecureClient session,String project,String thread)throws JSONException{
        JSONArray rows=result.getJSONArray("exchanges");StringBuilder text=new StringBuilder();
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);
            text.append("user [").append(r.getString("state")).append("]: ").append(r.getString("prompt")).append("\n\n");
            JSONArray files=r.optJSONArray("attachments");
            if(files!=null)for(int f=0;f<files.length();f++)text.append("Attachment: ").append(files.getString(f)).append("\n");
            if(!r.getString("response").isEmpty())text.append("assistant: ").append(r.getString("response")).append("\n\n");
            if(r.optBoolean("truncated"))text.append("[Full original exchange remains on desktop.]\n\n");
        }
        Long before=result.isNull("before")?null:result.getLong("before");
        runOnUiThread(()->{if(!scopeCurrent(session,project,thread))return;olderBefore=before;
            if(prepend){transcript.setText(text.toString()+transcript.getText());scroll.scrollTo(0,0);}
            else{transcript.setText(text);scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));}
        });
    }
    private void loadOlder(){
        if(client==null||busy||activeProject.isEmpty()||olderBefore==null){report("No older shared page available.");return;}
        SecureClient session=client;String project=activeProject,thread=activeThread;Long before=olderBefore;browsingOlder=true;busy=true;
        network.execute(()->{try{JSONObject page=session.sharedHistory(project,thread,before);
            if(scopeCurrent(session,project,thread))showShared(page,true,session,project,thread);
        }catch(Exception e){report("Could not read older messages: "+e.getMessage());}finally{busy=false;}});
    }
    private void chooseProjects(){
        if(client==null||busy){report("Connect first.");return;}
        if(pendingFiles.length()>0){report("Send or clear the attached files in this conversation first.");return;}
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
        busy=true;network.execute(()->{boolean ok=false;try{displayCurrent(client);ok=true;}catch(Exception e){report("Selected conversation unavailable: "+e.getMessage());}finally{busy=false;}
            if(ok&&!project.isEmpty())runOnUiThread(()->{if(deferredShare!=null&&project.equals(activeProject)&&thread.equals(activeThread))confirmFiles(deferredShare);});});
    }
    private void beginScopeOperation(String project,String thread,String prompt,String kind,String label){
        if(busy||!prefs.getString("scope_op_id","").isEmpty())return;
        String id=java.util.UUID.randomUUID().toString().replace("-","");
        if(!prefs.edit().putString("scope_op_id",id).putString("scope_op_project",project).putString("scope_op_thread",thread)
                .putString("scope_op_prompt",prompt).putString("scope_op_kind",kind).putString("scope_op_label",label).commit()){
            report("Could not save operation.");return;}
        resumeScopeOperation();
    }
    private String formatCounts(JSONObject counts){
        java.util.ArrayList<String> keys=new java.util.ArrayList<>();
        counts.keys().forEachRemaining(keys::add);java.util.Collections.sort(keys);
        StringBuilder out=new StringBuilder();
        for(String key:keys){if(out.length()>0)out.append(", ");out.append(key).append(": ").append(counts.optInt(key));}
        return out.length()==0?"none":out.toString();
    }
    private void openWorkProgress(){
        if(client==null||busy){report("Connect first.");return;}
        if(activeProject.isEmpty()||activeThread.isEmpty()){report("Choose an authorised desktop chat to see its original work queue.");return;}
        if(!prefs.getString("scope_op_id","").isEmpty()){resumeScopeOperation();return;}
        String project=activeProject,thread=activeThread,label=prefs.getString("shared_label","Desktop chat");busy=true;
        network.execute(()->{try{
            JSONObject result=client.sharedWork(project,thread);
            JSONObject policy=result.getJSONObject("policy"),work=result.getJSONObject("work"),planning=result.getJSONObject("planning");
            StringBuilder out=new StringBuilder("Recorded queue admission: ");
            out.append(policy.getBoolean("admission_allowed")?"available":"held or unavailable").append("\n");
            if(policy.getBoolean("global_paused"))out.append("Global queue is paused.\n");
            if(policy.getBoolean("project_removed"))out.append("Project is removed from scheduling.\n");
            if(policy.getBoolean("project_held"))out.append("Project is held.\n");
            if(policy.getBoolean("task_held"))out.append("Conversation future work is held.\n");
            out.append("Other model readiness, execution and approval rules still apply.\n\nWork records: ").append(formatCounts(work.getJSONObject("counts"))).append("\n");
            JSONArray jobs=work.getJSONArray("jobs");
            for(int n=0;n<jobs.length();n++){
                JSONObject job=jobs.getJSONObject(n);
                out.append("\nJob #").append(job.getLong("id")).append(" — ").append(job.getString("mode")).append(" / ").append(job.getString("state")).append("\n").append(job.optString("detail"));
                JSONObject steps=job.getJSONObject("steps");if(steps.length()>0)out.append("\nFile stages: ").append(formatCounts(steps)).append(" (not runtime proof)");
                String action=job.optString("next_action","");if(!action.isEmpty())out.append("\n").append(action);out.append("\n");
            }
            if(work.getBoolean("more"))out.append("\nMore records exist in the desktop queue.\n");
            out.append("\nPlanning / owner work receipts: ").append(planning.getInt("count")).append("\n");
            JSONArray requests=planning.getJSONArray("requests");
            for(int n=0;n<requests.length();n++){
                JSONObject r=requests.getJSONObject(n);out.append("\nRequest #").append(r.getLong("id")).append(" — ").append(r.getString("state")).append("\n").append(r.optString("detail"));
                if(!r.isNull("draft_id"))out.append("\nDraft #").append(r.getLong("draft_id")).append(": ").append(r.getString("draft_state"));
                if(!r.isNull("queued_job_id"))out.append(" → Job #").append(r.getLong("queued_job_id"));
                String action=r.optString("next_action","");if(!action.isEmpty())out.append("\n").append(action);out.append("\n");
            }
            if(planning.getBoolean("more"))out.append("\nMore original planning records exist.\n");
            final boolean held=policy.getBoolean("task_held"),canControl=policy.getBoolean("task_known")&&!policy.getBoolean("project_removed");
            final String message=out.toString();
            runOnUiThread(()->{
                if(!project.equals(activeProject)||!thread.equals(activeThread))return;
                AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle(label+" — Work")
                    .setMessage(message).setNegativeButton("Close",null).setNeutralButton("Refresh",(d,w)->openWorkProgress());
                if(canControl)dialog.setPositiveButton(held?"Resume future work":"Hold future work",(d,w)->{
                    if(!project.equals(activeProject)||!thread.equals(activeThread))return;
                    String operation=held?"resume":"hold";
                    new AlertDialog.Builder(this).setTitle(held?"Resume this conversation's queue?":"Hold this conversation's future work?")
                        .setMessage(held?"Release only this conversation's hold. Existing approvals and other holds remain.":"Prevent new work admission for this conversation; work already running continues. No files or approvals change.")
                        .setPositiveButton(held?"Resume":"Hold",(c,v)->beginScopeOperation(project,thread,"",operation,label))
                        .setNegativeButton("Cancel",null).show();
                });
                dialog.show();
            });
        }catch(Exception e){report("Scoped work progress unavailable: "+e.getMessage());}finally{busy=false;}});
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
            if(!result.getString("state").equals("accepted"))throw new IllegalStateException(result.optString("error","Conversation operation failed."));
            if(kind.equals("hold")||kind.equals("resume")){
                report(result.optString("detail","Queue operation accepted."));
                if(project.equals(activeProject)&&thread.equals(activeThread)){browsingOlder=false;displayCurrent(client);}
            }else{
                String selected=result.getString("conversation");String finalLabel=kind.equals("create")?label+" / "+prompt:label;
                runOnUiThread(()->selectShared(project,selected,finalLabel));
            }
        }catch(Exception e){report("Conversation operation: "+e.getMessage());}finally{busy=false;}});
    }
    private void display(JSONObject data,SecureClient session,String project,String thread)throws JSONException{
        JSONArray rows=data.getJSONArray("messages");StringBuilder text=new StringBuilder();
        for(int i=0;i<rows.length();i++){JSONObject r=rows.getJSONObject(i);text.append(r.getString("role")).append(" [").append(r.optString("state","")).append("]: ").append(r.getString("content")).append("\n\n");}
        runOnUiThread(()->{if(!scopeCurrent(session,project,thread))return;transcript.setText(text);scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));});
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
    @Override protected void onResume(){
        super.onResume();resumed=true;poll.removeCallbacks(refreshTask);poll.postDelayed(refreshTask,5000);
    }
    @Override protected void onPause(){
        resumed=false;poll.removeCallbacks(refreshTask);super.onPause();
    }
    @Override protected void onDestroy(){resumed=false;poll.removeCallbacks(refreshTask);network.shutdownNow();super.onDestroy();}
}
