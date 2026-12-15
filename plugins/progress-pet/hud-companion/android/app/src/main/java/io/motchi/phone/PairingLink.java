package io.motchi.phone;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.io.IOException;
import java.util.Locale;
import org.json.JSONObject;

/** Strict, allowlisted pairing data. Parsing never consumes an invitation. */
final class PairingLink {
 final String hostId,channel,endpoint,certificateSHA256,relay,scope;
 final byte[] key;
 final double expiresAt;
 private PairingLink(JSONObject value,boolean stored) throws Exception {
  if(value.optInt("version")!=1)throw new IOException("This pairing link uses an unsupported version.");
  hostId=hex(value.getString("hostId"),32);channel=hex(value.getString("channel"),32);
  key=PhoneCrypto.decode(value.getString("key"),32);if(key.length!=32)throw new IOException("Invalid pairing key.");
  endpoint=origin(value.getString("endpoint"),false);certificateSHA256=hex(value.getString("certificateSHA256"),64);
  relay=value.optString("relay","").isEmpty()?"":origin(value.getString("relay"),true);
  scope=value.getString("scope");if(!scope.equals("status")&&!scope.equals("control"))throw new IOException("Invalid phone access scope.");
  expiresAt=stored?value.getDouble("expiresAt"):0;
  if(stored&&(!Double.isFinite(expiresAt)||expiresAt<=System.currentTimeMillis()/1000.))throw new IOException("Phone access expired. Create a new pairing link on the Mac.");
 }
 private static String hex(String value,int length) throws IOException {if(value.length()!=length||!value.matches("[a-f0-9]+"))throw new IOException("Invalid pairing identity.");return value;}
 static String origin(String value,boolean isRelay) throws Exception {
  URI uri=new URI(value);
  if(!"https".equals(uri.getScheme())||uri.getHost()==null||uri.getRawUserInfo()!=null||uri.getRawQuery()!=null||uri.getRawFragment()!=null||!(uri.getRawPath().isEmpty()||uri.getRawPath().equals("/"))||uri.getPort()==0||uri.getPort()>65535)
   throw new IOException(isRelay?"Relay URL must be a valid HTTPS origin.":"Use the HTTPS connection from the Mac's pairing link.");
  if(isRelay&&uri.getPort()==8080)throw new IOException("Relay URL cannot use public port 8080. Use HTTPS on port 443.");
  return "https://"+uri.getRawAuthority();
 }
 static PairingLink parse(String text) throws Exception {
  if(text==null||text.length()>10000)throw new IOException("Paste the complete Motchi pairing link.");
  URI uri=new URI(text.trim());
  boolean isApp="motchi".equals(uri.getScheme())&&"pair".equals(uri.getHost())&&uri.getPort()==-1&&uri.getRawPath().isEmpty();
  boolean isWeb="https".equals(uri.getScheme())&&uri.getHost()!=null&&("/phone/".equals(uri.getRawPath())||"/phone".equals(uri.getRawPath()));
  if((!isApp&&!isWeb)||uri.getRawUserInfo()!=null||uri.getRawQuery()!=null||uri.getRawFragment()==null)throw new IOException("Scan the Motchi pairing QR code or use the 9-digit pairing code.");
  return new PairingLink(new JSONObject(new String(PhoneCrypto.decode(uri.getRawFragment(),8000),StandardCharsets.UTF_8)),false);
 }
 static PairingLink restore(String text) throws Exception {return new PairingLink(new JSONObject(text),true);}
 PairingLink paired(JSONObject response) throws Exception {
  if(!response.optBoolean("paired")||!scope.equals(response.optString("scope")))throw new IOException("The Mac returned an unexpected pairing scope.");
  return new PairingLink(toJson().put("channel",response.getString("channel")).put("key",response.getString("key")).put("expiresAt",response.getDouble("expiresAt")),true);
 }
 JSONObject toJson() throws Exception {return new JSONObject().put("version",1).put("hostId",hostId).put("channel",channel).put("key",PhoneCrypto.encode(key)).put("endpoint",endpoint).put("certificateSHA256",certificateSHA256).put("relay",relay).put("scope",scope).put("expiresAt",expiresAt);}
 boolean hasRelay(){return relay!=null&&!relay.isEmpty();}
 boolean isQuickTunnel(){return hasRelay()&&relay.toLowerCase(Locale.ROOT).contains(".trycloudflare.com");}
 String shortHostId(){return hostId.length()>=12?hostId.substring(0,8)+"…"+hostId.substring(hostId.length()-4):hostId;}
 String shortPin(){return certificateSHA256.length()>=16?certificateSHA256.substring(0,12)+"…":certificateSHA256;}
 String modeLabel(){return hasRelay()?(isQuickTunnel()?"Remote relay (test quick tunnel)":"Remote HTTPS relay + nearby"):"Nearby Wi-Fi only";}
 String scopeLabel(){return scope.equals("control")?"Conversation & explicit tasks":"Read-only project status";}
 String summary(){
  StringBuilder sb=new StringBuilder();
  sb.append("Host ID: ").append(shortHostId())
    .append("\nNearby HTTPS: ").append(endpoint)
    .append("\nRemote relay: ").append(hasRelay()?relay:"Not configured (nearby Wi-Fi only)");
  if(isQuickTunnel())sb.append("\nNote: trycloudflare.com quick tunnel is test-only.");
  sb.append("\nAccess scope: ").append(scopeLabel())
    .append("\n\nOnly pair with a link shown on your own Motchi host.");
  return sb.toString();
 }
}
