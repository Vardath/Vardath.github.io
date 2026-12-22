package org.vardath.cobblemobile;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;

final class MobileFiles {
    static final int COUNT=8, LIMIT=20*1024*1024, TOTAL=40*1024*1024;
    final Context context;
    final File folder;
    MobileFiles(Context c){context=c;folder=new File(c.getNoBackupFilesDir(),"pending-attachments");}
    File path(String id)throws IOException{
        if(!id.matches("[0-9a-f]{32}"))throw new IOException("Invalid file ID");
        if(!folder.isDirectory()&&!folder.mkdir())throw new IOException("Could not create private file storage");
        return new File(folder,id);
    }
    JSONArray load(android.content.SharedPreferences prefs)throws JSONException{
        return new JSONArray(prefs.getString("pending_files","[]"));
    }
    JSONObject copy(Uri uri,int remaining)throws Exception{
        if(uri==null||!"content".equals(uri.getScheme()))throw new IOException("Choose a file from Android's file picker");
        ContentResolver r=context.getContentResolver();
        String name=null,mime=r.getType(uri);
        try(Cursor c=r.query(uri,new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE},null,null,null)){
            if(c!=null&&c.moveToFirst()){
                int n=c.getColumnIndex(OpenableColumns.DISPLAY_NAME),sz=c.getColumnIndex(OpenableColumns.SIZE);
                if(n>=0)name=c.getString(n);
                if(sz>=0&&!c.isNull(sz)&&c.getLong(sz)>Math.min(LIMIT,remaining))throw new IOException("File exceeds attachment limit");
            }
        }
        if(name==null||!name.matches("[\\p{L}\\p{N}_][\\p{L}\\p{N}_ .()+@-]{0,119}")||name.contains("..")||name.endsWith(".")||name.endsWith(" "))
            throw new IOException("Choose a file with a simple supported filename");
        if(mime==null)mime="application/octet-stream";
        String id=UUID.randomUUID().toString().replace("-","");File out=path(id);
        MessageDigest hash=MessageDigest.getInstance("SHA-256");int size=0;boolean saved=false;
        try{
            try(InputStream in=r.openInputStream(uri); FileOutputStream stream=new FileOutputStream(out)){
                if(in==null)throw new IOException("Cannot open selected file");
                byte[] bytes=new byte[32768];int n;
                while((n=in.read(bytes))!=-1){
                    if(n==0)continue;
                    if(size+n>LIMIT||size+n>remaining)throw new IOException("File exceeds attachment limit");
                    stream.write(bytes,0,n);hash.update(bytes,0,n);size+=n;
                }
                if(size==0)throw new IOException("Selected file is empty");
                stream.getFD().sync();
            }
            JSONObject info=new JSONObject().put("id",id).put("name",name).put("mime",mime)
                .put("digest",SecureClient.hex(hash.digest())).put("size",size);
            saved=true;return info;
        }finally{if(!saved)out.delete();}
    }
    byte[] read(JSONObject file)throws Exception{
        int wanted=file.getInt("size");if(wanted<=0||wanted>LIMIT)throw new IOException("Saved attachment exceeds limit");
        File f=path(file.getString("id"));if(f.length()!=wanted)throw new IOException("Saved attachment changed");
        byte[] raw=new byte[wanted];
        try(DataInputStream in=new DataInputStream(new FileInputStream(f))){in.readFully(raw);if(in.read()!=-1)throw new IOException("Saved attachment changed");}
        if(!SecureClient.hex(SecureClient.digest(raw)).equals(file.getString("digest")))throw new IOException("Saved attachment changed");
        return raw;
    }
    void remove(JSONArray files){
        for(int i=0;i<files.length();i++)try{path(files.getJSONObject(i).getString("id")).delete();}catch(Exception ignored){}
    }
    void cleanupOrphans(JSONArray files){
        Set<String> keep=new HashSet<>();
        for(int i=0;i<files.length();i++)try{keep.add(files.getJSONObject(i).getString("id"));}catch(Exception ignored){}
        File[] contents=folder.listFiles();
        if(contents!=null)for(File f:contents)if(f.isFile()&&!keep.contains(f.getName())&&f.getName().matches("[0-9a-f]{32}"))f.delete();
    }
}
