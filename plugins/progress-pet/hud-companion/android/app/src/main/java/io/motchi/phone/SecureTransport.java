package io.motchi.phone;

import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.UUID;
import javax.net.ssl.*;
import org.json.*;

/** One encrypted request, at most two routes. Retry never creates another request. */
final class SecureTransport {
 interface Exchange {byte[] post(String target,String pin,byte[] packet) throws Exception;}
 static final class ApiError extends IOException {final int status;ApiError(int status,String message){super(message);this.status=status;}}
 private final Exchange exchange;
 SecureTransport(){this(SecureTransport::postHttps);}
 SecureTransport(Exchange exchange){this.exchange=exchange;}
 JSONObject request(PairingLink route,String method,String path,JSONObject body) throws Exception {
  if(!("GET".equals(method)||"POST".equals(method))||!path.startsWith("/api/")||path.length()>2000||path.contains("\n")||path.contains("\r")||("GET".equals(method)&&body!=null))throw new IOException("Unsupported phone request.");
  if(route.expiresAt>0&&route.expiresAt<=System.currentTimeMillis()/1000.)throw new IOException("Phone access expired. Pair again on your Mac.");
  String identity=UUID.randomUUID().toString();byte[] nonce=new byte[12];new SecureRandom().nextBytes(nonce);String nonceText=PhoneCrypto.encode(nonce);
  JSONObject clear=new JSONObject().put("id",identity).put("at",System.currentTimeMillis()/1000.).put("method",method).put("path",path).put("body",body==null?JSONObject.NULL:body);
  byte[] cipher=PhoneCrypto.seal(route.key,nonce,clear.toString().getBytes(StandardCharsets.UTF_8),"motchi-phone-v1|request|"+route.channel,"request");
  byte[] packet=new JSONObject().put("version",1).put("channel",route.channel).put("nonce",nonceText).put("ciphertext",PhoneCrypto.encode(cipher)).toString().getBytes(StandardCharsets.UTF_8);
  if(packet.length>4000000)throw new IOException("Encrypted request is too large.");
  byte[] raw;
  try{raw=exchange.post(route.endpoint+"/v1/phone",route.certificateSHA256,packet);}
  catch(IOException failure){if(route.relay.isEmpty())throw new IOException("Nearby Mac connection unavailable; no remote relay is configured. Delivery may be pending. Check the saved receipt.",failure);raw=exchange.post(route.relay+"/v1/request/"+route.hostId,null,packet);}
  if(raw.length>4000000)throw new IOException("Encrypted response is too large.");
  JSONObject reply=new JSONObject(new String(raw,StandardCharsets.UTF_8));
  if(reply.optInt("version")!=1||!route.channel.equals(reply.optString("channel")))throw new IOException("Response channel did not match this phone.");
  byte[] decoded=PhoneCrypto.open(route.key,PhoneCrypto.decode(reply.getString("nonce"),12),PhoneCrypto.decode(reply.getString("ciphertext"),3000000),"motchi-phone-v1|response|"+route.channel+"|"+nonceText,"response");
  JSONObject result=new JSONObject(new String(decoded,StandardCharsets.UTF_8));
  if(!identity.equals(result.optString("id")))throw new IOException("Response identity did not match this request.");
  int status=result.getInt("status");JSONObject response=result.getJSONObject("body");if(status<100||status>599)throw new IOException("Invalid response status.");
  if(status>=400)throw new ApiError(status,response.optString("error","The Mac could not finish this request."));return response;
 }
 private static void verifyLeaf(X509Certificate[] chain,String pin) throws CertificateException {
  if(chain==null||chain.length==0)throw new CertificateException("Missing Mac certificate.");chain[0].checkValidity();
  try{byte[] actual=MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded()),expected=new byte[32];for(int i=0;i<32;i++)expected[i]=(byte)Integer.parseInt(pin.substring(i*2,i*2+2),16);if(!MessageDigest.isEqual(actual,expected))throw new CertificateException("Mac certificate changed. Pair again using its current link.");}
  catch(GeneralSecurityException|IndexOutOfBoundsException|NumberFormatException e){throw new CertificateException("Mac certificate could not be verified.",e);}
 }
 static byte[] postHttps(String target,String pin,byte[] packet) throws Exception {
  URL url=new URL(target);if(!"https".equals(url.getProtocol()))throw new IOException("HTTPS is required.");
  HttpsURLConnection connection=(HttpsURLConnection)url.openConnection();
  if(pin!=null){
   X509TrustManager trust=new X509TrustManager(){public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}public void checkClientTrusted(X509Certificate[] chain,String auth) throws CertificateException{throw new CertificateException("Client trust is not supported.");}public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException{verifyLeaf(chain,pin);}};
   SSLContext ssl=SSLContext.getInstance("TLS");ssl.init(null,new TrustManager[]{trust},new SecureRandom());connection.setSSLSocketFactory(ssl.getSocketFactory());
   // The QR's exact leaf pin identifies the Mac, whose local cert has no DNS SAN.
   // This verifier and trust manager belong only to this connection, never globals.
   connection.setHostnameVerifier((host,session)->{try{verifyLeaf(new X509Certificate[]{(X509Certificate)session.getPeerCertificates()[0]},pin);return true;}catch(Exception error){return false;}});
  }
  connection.setInstanceFollowRedirects(false);connection.setConnectTimeout(4000);connection.setReadTimeout(35000);connection.setRequestMethod("POST");connection.setDoOutput(true);connection.setRequestProperty("Content-Type","application/json");connection.setRequestProperty("Accept","application/json");connection.setFixedLengthStreamingMode(packet.length);
  try{
   try(OutputStream output=connection.getOutputStream()){output.write(packet);}
   int status=connection.getResponseCode();if(status<200||status>=300)throw new IOException("Connection returned HTTP "+status+". Check the existing receipt before sending again.");
   ByteArrayOutputStream result=new ByteArrayOutputStream();byte[] buffer=new byte[8192];
   try(InputStream input=connection.getInputStream()){int count;while((count=input.read(buffer))!=-1){if(result.size()+count>4000000)throw new IOException("Encrypted response is too large.");result.write(buffer,0,count);}}
   return result.toByteArray();
  }finally{connection.disconnect();}
 }
}
