import com.freerdp.freerdpcore.security.CobbleRdpPolicy;

/** No Android, network, credentials or OS actions. */
public class RdpPolicyCheck {
    private static void require(boolean x,String why){if(!x)throw new AssertionError(why);}
    public static void main(String[] args){
        boolean fixture=args.length==1&&args[0].equals("fixture");
        require(CobbleRdpPolicy.securityArgument().equals(fixture?"/sec:tls":"/sec:nla"),"wrong build security mode");
        require(CobbleRdpPolicy.allowsEndpoint("https://127.0.0.1:8768","127.0.0.1:3389","127.0.0.1",3389),"owned loopback");
        require(CobbleRdpPolicy.allowsEndpoint("https://192.168.1.5:8768","192.168.1.5:3390","192.168.1.5",3390)==!fixture,"private host / fixture restriction");
        require(CobbleRdpPolicy.allowsEndpoint("https://100.64.1.5:8768","100.64.1.5:3389","100.64.1.5",3389)==!fixture,"trusted VPN range");
        String[] forbidden={"8.8.8.8","0.0.0.0","169.254.1.2","192.168.001.5","192.168.1.256","localhost","::1"};
        for(String host:forbidden)require(!CobbleRdpPolicy.allowsEndpoint("https://"+host+":8768",host+":3389",host,3389),"forbidden host");
        require(!CobbleRdpPolicy.allowsEndpoint("https://127.0.0.1:8768","127.0.0.2:3389","127.0.0.2",3389),"different host");
        require(!CobbleRdpPolicy.allowsEndpoint("https://127.0.0.1:8768","127.0.0.1:3390","127.0.0.1",3389),"different port");
        require(!CobbleRdpPolicy.allowsEndpoint("https://fake@127.0.0.1:8768","127.0.0.1:3389","127.0.0.1",3389),"userinfo");
        require(!CobbleRdpPolicy.allowsEndpoint("https://127.0.0.1:8768/path","127.0.0.1:3389","127.0.0.1",3389),"unexpected path");
        require(!CobbleRdpPolicy.allowsEndpoint("http://127.0.0.1:8768","127.0.0.1:3389","127.0.0.1",3389),"cleartext");
        System.out.println("Cobble RDP policy checks passed for "+(fixture?"isolated TLS fixture":"production Windows NLA"));
    }
}
