package org.vardath.cobblemobile;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import org.json.JSONObject;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.*;
import java.security.spec.ECGenParameterSpec;
import javax.net.ssl.*;

final class SecureClient {
    private final String endpoint, pin;
    private final KeyStore keys;
    private static final String ALIAS = "cobble-mobile-device";
    SecureClient(String endpoint, String pin) throws Exception {
        URL url = new URL(endpoint);
        if (!url.getProtocol().equals("https") || url.getHost().isEmpty() || url.getPort()<1 ||
            url.getUserInfo()!=null || url.getQuery()!=null || url.getRef()!=null ||
            !(url.getPath().isEmpty() || url.getPath().equals("/"))) throw new SecurityException("HTTPS host and explicit port only");
        if (!pin.matches("[0-9a-fA-F]{64}")) throw new SecurityException("Expected desktop SHA-256 certificate fingerprint");
        this.endpoint = endpoint.replaceAll("/+$", "");
        this.pin = pin.toLowerCase(java.util.Locale.ROOT);
        keys=KeyStore.getInstance("AndroidKeyStore"); keys.load(null);
        if (!keys.containsAlias(ALIAS)) {
            KeyPairGenerator generator=KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC,"AndroidKeyStore");
            generator.initialize(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN|KeyProperties.PURPOSE_VERIFY)
                .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256).build());
            generator.generateKeyPair();
        }
    }
    static String hex(byte[] value) { StringBuilder b=new StringBuilder(); for(byte x:value)b.append(String.format(java.util.Locale.ROOT,"%02x",x & 255));return b.toString(); }
    static byte[] digest(byte[] data) throws GeneralSecurityException { return MessageDigest.getInstance("SHA-256").digest(data); }
    static String b64(byte[] data){return Base64.encodeToString(data,Base64.NO_WRAP|Base64.URL_SAFE|Base64.NO_PADDING);}
    String deviceId() throws Exception {return hex(digest(keys.getCertificate(ALIAS).getPublicKey().getEncoded()));}
    JSONObject pair(String code) throws Exception {
        JSONObject data=new JSONObject().put("code",code).put("public_key",b64(keys.getCertificate(ALIAS).getPublicKey().getEncoded()));
        return request("/pair",data,false);
    }
    JSONObject chat(String prompt,String id,String kind) throws Exception {return request("/chat",new JSONObject().put("prompt",prompt).put("request_id",id).put("kind",kind),true);}
    JSONObject history() throws Exception {return request("/history",new JSONObject(),true);}
    private SSLContext tls() throws Exception {
        X509TrustManager trust=new X509TrustManager() {
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] c,String a)throws CertificateException{throw new CertificateException("Not a client verifier");}
            public void checkServerTrusted(X509Certificate[] c,String a)throws CertificateException{
                try {
                    // One explicitly pinned, locally issued leaf; expiry and hostname remain enforced.
                    if(c==null || c.length!=1 || !MessageDigest.isEqual(hex(digest(c[0].getEncoded())).getBytes(StandardCharsets.US_ASCII),pin.getBytes(StandardCharsets.US_ASCII)))
                        throw new CertificateException("Desktop identity changed");
                    c[0].checkValidity(); c[0].verify(c[0].getPublicKey());
                } catch(GeneralSecurityException e){throw new CertificateException(e);}
            }
        };
        SSLContext context=SSLContext.getInstance("TLS");context.init(null,new TrustManager[]{trust},new SecureRandom());return context;
    }
    JSONObject projects() throws Exception {return request("/projects",new JSONObject(),true);}
    String viewerEpoch() throws Exception {
        String epoch=requestRaw("/projects",new byte[]{123,125},true,"application/json; charset=utf-8",4000,4000).getString("pairing_epoch");
        if(!epoch.matches("[0-9a-f]{64}"))throw new SecurityException("Viewer authorization unavailable");
        return epoch;
    }

    JSONObject threads(String project) throws Exception {return request("/threads",new JSONObject().put("project",project),true);}
    JSONObject sharedHistory(String project,String thread,Long before) throws Exception {
        JSONObject data=new JSONObject().put("project",project).put("thread",thread);
        if(before!=null)data.put("before",before.longValue());
        return request("/shared-history",data,true);
    }
    JSONObject sharedSubmit(String project,String thread,String prompt,String id,String kind) throws Exception {
        return request("/shared-submit",new JSONObject().put("project",project).put("thread",thread)
                .put("prompt",prompt).put("request_id",id).put("kind",kind),true);
    }
    JSONObject sharedWork(String project,String thread) throws Exception {
        return request("/shared-work",new JSONObject().put("project",project).put("thread",thread),true);
    }
    JSONObject sharedResult(String project,String id) throws Exception {
        return request("/shared-result",new JSONObject().put("project",project).put("request_id",id),true);
    }
    JSONObject upload(String project,String thread,JSONObject file,byte[] body)throws Exception{
        JSONObject meta=new JSONObject().put("project",project).put("thread",thread)
           .put("file_id",file.getString("id")).put("name",file.getString("name")).put("mime",file.getString("mime"))
           .put("size",body.length).put("digest",file.getString("digest"));
        byte[] head=meta.toString().getBytes(StandardCharsets.UTF_8);
        if(head.length>4096||body.length<1||body.length>MobileFiles.LIMIT)throw new IOException("Attachment exceeds limit");
        byte[] wire=new byte[4+head.length+body.length];
        java.nio.ByteBuffer.wrap(wire).putInt(head.length).put(head).put(body);
        return requestRaw("/shared-upload",wire,true,"application/octet-stream");
    }
    JSONObject sharedSubmitFiles(String project,String thread,String prompt,String id,org.json.JSONArray files)throws Exception{
        return request("/shared-submit",new JSONObject().put("project",project).put("thread",thread)
            .put("prompt",prompt).put("request_id",id).put("kind","chat").put("files",files),true);
    }
    private JSONObject request(String path,JSONObject data,boolean signed)throws Exception{
        return requestRaw(path,data.toString().getBytes(StandardCharsets.UTF_8),signed,"application/json; charset=utf-8");
    }
    private JSONObject requestRaw(String path,byte[] body,boolean signed,String contentType)throws Exception {
        return requestRaw(path,body,signed,contentType,10000,180000);
    }
    private JSONObject requestRaw(String path,byte[] body,boolean signed,String contentType,int connectTimeout,int readTimeout)throws Exception {
        HttpsURLConnection conn=(HttpsURLConnection)new URL(endpoint+path).openConnection();
        conn.setSSLSocketFactory(tls().getSocketFactory()); // do not replace hostname verification
        conn.setInstanceFollowRedirects(false); conn.setConnectTimeout(connectTimeout); conn.setReadTimeout(readTimeout);
        conn.setRequestMethod("POST");conn.setDoOutput(true);conn.setFixedLengthStreamingMode(body.length);
        conn.setRequestProperty("Content-Type",contentType);
        if(signed){
            byte[] nonce=new byte[32];new SecureRandom().nextBytes(nonce);
            String timestamp=Long.toString(System.currentTimeMillis()/1000), n=b64(nonce), id=deviceId();
            String payload="POST\n"+path+"\n"+id+"\n"+timestamp+"\n"+n+"\n"+hex(digest(body));
            Signature signer=Signature.getInstance("SHA256withECDSA");signer.initSign((PrivateKey)keys.getKey(ALIAS,null));
            signer.update(payload.getBytes(StandardCharsets.US_ASCII));
            conn.setRequestProperty("X-Cobble-Device",id);conn.setRequestProperty("X-Cobble-Time",timestamp);
            conn.setRequestProperty("X-Cobble-Nonce",n);conn.setRequestProperty("X-Cobble-Signature",b64(signer.sign()));
        }
        try {
            try(OutputStream out=conn.getOutputStream()){out.write(body);}
            int status=conn.getResponseCode();
            if(status!=200)throw new IOException("Desktop rejected request (HTTP "+status+")");
            try(InputStream in=conn.getInputStream(); ByteArrayOutputStream bytes=new ByteArrayOutputStream()){
                byte[] buffer=new byte[4096]; int count;
                while((count=in.read(buffer))!=-1){if(bytes.size()+count>262144)throw new IOException("Reply too large");bytes.write(buffer,0,count);}
                return new JSONObject(bytes.toString("UTF-8"));
            }
        } finally {conn.disconnect();}
    }
}
