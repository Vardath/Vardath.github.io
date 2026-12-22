package com.freerdp.freerdpcore.security;

import java.net.URI;

/** Approved connection policy, no credentials or arbitrary command arguments. */
public final class CobbleRdpPolicy {
    // prepare_viewer.py changes this only for an explicitly isolated CI APK
    // using a distinct application ID. Production always requires Windows NLA.
    private static final boolean OWNED_CI_FIXTURE = false;
    private CobbleRdpPolicy() {}
    public static String securityArgument(){return OWNED_CI_FIXTURE?"/sec:tls":"/sec:nla";}
    public static boolean allowsEndpoint(String pairedEndpoint,String selected,String host,int port){
        try {
            URI chat=URI.create(pairedEndpoint);
            if(!"https".equals(chat.getScheme())||chat.getUserInfo()!=null||chat.getQuery()!=null||
               chat.getFragment()!=null||chat.getPort()<1||chat.getPort()>65535||
               !(chat.getPath().isEmpty()||"/".equals(chat.getPath())))return false;
            if(!privateIpv4(host)||!host.equals(chat.getHost())||port<1||port>65535||
               !(host+":"+port).equals(selected))return false;
            return !OWNED_CI_FIXTURE||("127.0.0.1".equals(host)&&port==3389);
        }catch(RuntimeException invalid){return false;}
    }
    static boolean privateIpv4(String host){
        if(host==null)return false;
        String[] parts=host.split("\\.",-1);
        if(parts.length!=4)return false;
        int[] ip=new int[4];
        for(int i=0;i<4;i++){
            if(!parts[i].matches("0|[1-9][0-9]{0,2}"))return false;
            ip[i]=Integer.parseInt(parts[i]);if(ip[i]>255)return false;
        }
        return ip[0]==10||ip[0]==127||(ip[0]==172&&ip[1]>=16&&ip[1]<=31)||
            (ip[0]==192&&ip[1]==168)||(ip[0]==100&&ip[1]>=64&&ip[1]<=127);
    }
}
