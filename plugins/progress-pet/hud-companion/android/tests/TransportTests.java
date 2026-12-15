package io.motchi.phone;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.*;
import java.net.InetSocketAddress;
import java.security.*;
import javax.net.ssl.*;
import com.sun.net.httpserver.*;
import org.json.*;

public final class TransportTests {
 static byte[] bytes(int length){byte[] result=new byte[length];for(int i=0;i<length;i++)result[i]=(byte)i;return result;}
 static void check(boolean value,String reason){if(!value)throw new AssertionError(reason);}
 interface Throwing {void run() throws Exception;}
 static void rejects(Throwing call,String reason) throws Exception {try{call.run();}catch(Exception expected){return;}throw new AssertionError(reason);}
 static JSONObject invitation() throws Exception {return new JSONObject().put("version",1).put("hostId","a".repeat(32)).put("channel","b".repeat(32)).put("key",PhoneCrypto.encode(bytes(32))).put("endpoint","https://192.168.1.10:8443").put("certificateSHA256","c".repeat(64)).put("relay","https://relay.example.invalid").put("scope","control");}
 static String link(JSONObject data){return "motchi://pair#"+PhoneCrypto.encode(data.toString().getBytes(StandardCharsets.UTF_8));}
 static byte[] response(PairingLink route,byte[] request,boolean wrongId) throws Exception {
  JSONObject packet=new JSONObject(new String(request,StandardCharsets.UTF_8));
  byte[] plain=PhoneCrypto.open(route.key,PhoneCrypto.decode(packet.getString("nonce"),12),PhoneCrypto.decode(packet.getString("ciphertext"),3000000),"motchi-phone-v1|request|"+route.channel,"request");
  JSONObject input=new JSONObject(new String(plain,StandardCharsets.UTF_8));
  JSONObject body=new JSONObject().put("id",wrongId?"wrong":input.getString("id")).put("status",200).put("body",new JSONObject().put("state","working"));
  byte[] nonce=bytes(12),cipher=PhoneCrypto.seal(route.key,nonce,body.toString().getBytes(StandardCharsets.UTF_8),"motchi-phone-v1|response|"+route.channel+"|"+packet.getString("nonce"),"response");
  return new JSONObject().put("version",1).put("channel",route.channel).put("nonce",PhoneCrypto.encode(nonce)).put("ciphertext",PhoneCrypto.encode(cipher)).toString().getBytes(StandardCharsets.UTF_8);
 }
 static void tls(String folder,String name,boolean expired) throws Exception {
  KeyStore keys=KeyStore.getInstance("PKCS12");try(InputStream input=Files.newInputStream(Path.of(folder,name+".p12"))){keys.load(input,"fixture-password".toCharArray());}
  KeyManagerFactory factory=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());factory.init(keys,"fixture-password".toCharArray());
  SSLContext ssl=SSLContext.getInstance("TLS");ssl.init(factory.getKeyManagers(),null,new SecureRandom());
  HttpsServer server=HttpsServer.create(new InetSocketAddress("127.0.0.1",0),0);server.setHttpsConfigurator(new HttpsConfigurator(ssl));
  server.createContext("/v1/phone",exchange->{byte[] body=exchange.getRequestBody().readAllBytes();exchange.sendResponseHeaders(200,body.length);try(var output=exchange.getResponseBody()){output.write(body);}});server.start();
  String target="https://127.0.0.1:"+server.getAddress().getPort()+"/v1/phone";
  String pin=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(keys.getCertificate("fixture").getEncoded()));byte[] packet="{\"fixture\":true}".getBytes(StandardCharsets.UTF_8);
  try{
   if(expired)rejects(()->SecureTransport.postHttps(target,pin,packet),"Expired pinned certificate must fail");
   else{
    check(Arrays.equals(packet,SecureTransport.postHttps(target,pin,packet)),"Exact valid certificate pin permits private TLS");
    rejects(()->SecureTransport.postHttps(target,"0".repeat(64),packet),"Wrong pin must fail");
    rejects(()->SecureTransport.postHttps(target,null,packet),"Relay must retain ordinary HTTPS trust after direct request");
   }
  }finally{server.stop(0);}
 }
 public static void main(String[] args) throws Exception {
  check(HexFormat.of().formatHex(PhoneCrypto.derive(bytes(32),"request")).equals("2fb7bba009b4155567055e6760c16f63dae6191c7d73c50b928989d0ac11c9a7"),"HKDF request key");
  check(HexFormat.of().formatHex(PhoneCrypto.derive(bytes(32),"response")).equals("15505000d9b61f64eda581edebc2e90e6b458b973129997e63266609f365a559"),"HKDF response key");
  byte[] plain="fixture message".getBytes(StandardCharsets.UTF_8),nonce=bytes(12),key=bytes(32);
  byte[] cipher=PhoneCrypto.seal(key,nonce,plain,"aad","request");
  check(Arrays.equals(plain,PhoneCrypto.open(key,nonce,cipher,"aad","request")),"Authenticated roundtrip");
  rejects(()->PhoneCrypto.open(key,nonce,cipher,"other","request"),"Wrong AAD must fail");
  rejects(()->PhoneCrypto.open(key,nonce,cipher,"aad","response"),"Direction separation must fail");
  cipher[0]^=1;rejects(()->PhoneCrypto.open(key,nonce,cipher,"aad","request"),"Tampering must fail");
  PairingLink route=PairingLink.parse(link(invitation()));
  check(route.endpoint.equals("https://192.168.1.10:8443")&&route.scope.equals("control"),"Invitation preserves route and scope");
  for(String field:List.of("hostId","channel","key","certificateSHA256")){JSONObject bad=invitation().put(field,"invalid");rejects(()->PairingLink.parse(link(bad)),"Bad "+field);}
  for(String endpoint:List.of("http://192.168.1.10:8443","https://user:pass@192.168.1.10","https://192.168.1.10/path","https://192.168.1.10?query=yes")){JSONObject bad=invitation().put("endpoint",endpoint);rejects(()->PairingLink.parse(link(bad)),"Bad endpoint");}
  rejects(()->PairingLink.parse(link(invitation().put("relay","https://relay.example.invalid:8080"))),"Relay port 8080 must be rejected");
  rejects(()->PairingLink.parse(link(invitation().put("relay","http://relay.example.invalid"))),"Non-HTTPS relay must be rejected");
  check(PairingLink.parse(link(invitation().put("relay","https://demo-test.trycloudflare.com"))).isQuickTunnel(),"Quick tunnel hostname detected");
  check(!route.isQuickTunnel()&&route.hasRelay(),"Normal HTTPS relay detected");
  check("https://github.com/101samuelai-ops/motchi-hub/raw/main/phone/Motchi-Phone.apk".equals(SecureTransport.UPDATE_APK_URL),"Public APK update URL must match motchi-hub phone/ asset");
  SecureTransport.HealthResult noRelay=SecureTransport.checkRelayHealth("");
  check(!noRelay.reachable&&noRelay.detail.contains("nearby"),"Empty relay reports nearby-only mode");
  SecureTransport.HealthResult badPort=SecureTransport.checkRelayHealth("https://relay.example.invalid:8080");
  check(!badPort.reachable&&badPort.detail.contains("8080"),"Health check rejects port 8080");
  rejects(()->SecureTransport.redeemPairingCode("http://relay.example.invalid","123456789"),"Pair code rejects HTTP relay");
  rejects(()->SecureTransport.redeemPairingCode("https://relay.example.invalid:8080","123456789"),"Pair code rejects port 8080");
  rejects(()->SecureTransport.redeemPairingCode("https://relay.example.invalid","12345678"),"Pair code requires 9 digits");
  rejects(()->PairingLink.parse("motchi://other#"+PhoneCrypto.encode(invitation().toString().getBytes(StandardCharsets.UTF_8))),"Only pair deep links");
  check(PairingLink.parse("https://relay.example.invalid/phone/#"+PhoneCrypto.encode(invitation().toString().getBytes(StandardCharsets.UTF_8))).scope.equals("control"),"Web /phone/# QR parses cleanly");
  check(PairingLink.parse("https://relay.example.invalid/phone#"+PhoneCrypto.encode(invitation().toString().getBytes(StandardCharsets.UTF_8))).scope.equals("control"),"Web /phone# QR parses cleanly");
  check(PairingLink.origin(SecureTransport.DEFAULT_RELAY_URL,true).startsWith("https://"),"Default relay URL must be valid HTTPS origin");
  final List<byte[]> packets=new ArrayList<>();final List<Boolean> directRoutes=new ArrayList<>();
  SecureTransport transport=new SecureTransport((target,pin,packet)->{packets.add(packet.clone());directRoutes.add(pin!=null);if(pin!=null)throw new IOException("Fixture direct network unavailable");return response(route,packet,false);});
  JSONObject result=transport.request(route,"POST","/api/control",new JSONObject().put("operation","fixture-operation"));
  check(result.getString("state").equals("working"),"Decrypt authenticated response");
  check(packets.size()==2&&Arrays.equals(packets.get(0),packets.get(1)),"Fallback must use identical packet and request ID");
  check(directRoutes.equals(List.of(true,false)),"Direct uses pin; relay uses ordinary HTTPS");
  check(!new String(packets.get(0),StandardCharsets.UTF_8).contains("fixture-operation"),"Operation content must not be relay plaintext");
  rejects(()->new SecureTransport((target,pin,packet)->response(route,packet,true)).request(route,"GET","/api/control",null),"Mismatched response identity");
  final byte[][] prior={null};SecureTransport replay=new SecureTransport((target,pin,packet)->{if(prior[0]==null)prior[0]=response(route,packet,false);return prior[0];});
  replay.request(route,"GET","/api/control",null);rejects(()->replay.request(route,"GET","/api/control",null),"A response from another request must fail nonce binding");
  PairingLink nearby=PairingLink.parse(link(invitation().put("relay","")));final int[] attempts={0};
  rejects(()->new SecureTransport((target,pin,packet)->{attempts[0]++;throw new IOException("Unreachable fixture");}).request(nearby,"POST","/api/control",new JSONObject().put("operation","retained-id")),"No relay means no remote retry");
  check(attempts[0]==1,"Uncertain sends must not create repeated requests");
  JSONObject paired=new JSONObject().put("paired",true).put("channel","d".repeat(32)).put("key",PhoneCrypto.encode(bytes(32))).put("scope","control").put("expiresAt",System.currentTimeMillis()/1000.+3600);
  PairingLink saved=route.paired(paired);check(saved.channel.equals("d".repeat(32))&&saved.hostId.equals(route.hostId),"New device key retains exact host route");
  check(PairingLink.restore(saved.toJson().toString()).channel.equals(saved.channel),"Keystore payload roundtrip");
  paired.put("scope","status");rejects(()->route.paired(paired),"Scope cannot silently change");
  tls(args[0],"valid",false);tls(args[0],"expired",true);
  String vectorPlain="{\"id\":\"00000000-0000-4000-8000-000000000001\",\"at\":1700000000,\"method\":\"POST\",\"path\":\"/api/pair\",\"body\":{\"name\":\"Fixture\"}}";
  String vectorChannel="a".repeat(32),aad="motchi-phone-v1|request|"+vectorChannel;
  JSONObject vector=new JSONObject().put("key",PhoneCrypto.encode(key)).put("nonce",PhoneCrypto.encode(nonce)).put("channel",vectorChannel).put("plaintext",vectorPlain).put("aad",aad).put("direction","request").put("ciphertext",PhoneCrypto.encode(PhoneCrypto.seal(key,nonce,vectorPlain.getBytes(StandardCharsets.UTF_8),aad,"request")));
  System.out.println("VECTOR "+vector);
  String responsePlain="{\"id\":\"00000000-0000-4000-8000-000000000001\",\"status\":200,\"body\":{\"paired\":true}}";
  String responseAAD="motchi-phone-v1|response|"+vectorChannel+"|"+PhoneCrypto.encode(nonce);
  System.out.println("VECTOR "+new JSONObject().put("key",PhoneCrypto.encode(key)).put("nonce",PhoneCrypto.encode(nonce)).put("channel",vectorChannel).put("plaintext",responsePlain).put("aad",responseAAD).put("direction","response").put("requestNonce",PhoneCrypto.encode(nonce)).put("ciphertext",PhoneCrypto.encode(PhoneCrypto.seal(key,nonce,responsePlain.getBytes(StandardCharsets.UTF_8),responseAAD,"response"))));
  byte[] pngFixture=new byte[]{(byte)0x89,'P','N','G',13,10,26,10,0,0,0,13,'I','H','D','R',0,0,0,4,0,0,0,4,8,2,0,0,0};
  byte[] txtFixture="ANDROID_DOC_MARKER_666".getBytes(StandardCharsets.UTF_8);
  AttachmentSpec.Item imgItem=AttachmentSpec.validate("../../shot.png","image/png",pngFixture,0,0);
  AttachmentSpec.Item docItem=AttachmentSpec.validate("notes.txt","text/plain",txtFixture,1,imgItem.size);
  check(imgItem.image&&"shot.png".equals(imgItem.name),"Android PNG attachment normalized and filename sanitized");
  check(!docItem.image&&"notes.txt".equals(docItem.name),"Android doc attachment validated");
  rejects(()->AttachmentSpec.validate("bad.png","image/png","not-png".getBytes(StandardCharsets.UTF_8),0,0),"Spoofed PNG bytes rejected");
  rejects(()->AttachmentSpec.validate("bad.exe","application/octet-stream",new byte[]{1,2,3},0,0),"Unsupported format rejected");
  rejects(()->AttachmentSpec.validate("big.txt","text/plain",new byte[1_500_001],0,0),"Oversized attachment >1.5 MB rejected");
  rejects(()->AttachmentSpec.validate("fifth.txt","text/plain",txtFixture,4,100),"More than 4 attachments rejected");
  packets.clear();
  JSONObject attReq=new JSONObject().put("operation","att-op-android").put("kind","discuss").put("selection","").put("text","").put("attachments",AttachmentSpec.toWireArray(List.of(imgItem,docItem)));
  JSONObject attRes=transport.request(route,"POST","/api/control",attReq);
  check("working".equals(attRes.getString("state")),"Encrypted attachment control payload succeeds");
  check(!new String(packets.get(0),StandardCharsets.UTF_8).contains(docItem.base64Data),"Encrypted packet must hide attachment bytes on wire");

  // Android draft retention: keep text + attachments during 'working', clear only submitted items on 'done', preserve other chats & uncertain/failed drafts.
  AttachmentSpec.DraftLedger ledger=new AttachmentSpec.DraftLedger();
  ledger.setText("chat-a","Initial prompt");
  ledger.attachmentsFor("chat-a").add(docItem);
  ledger.setText("chat-b","Other chat draft");
  ledger.attachmentsFor("chat-b").add(imgItem);
  ledger.beginSubmit("op-1","chat-a","Initial prompt",List.of(docItem));
  check(!ledger.applyTerminalState("op-1","working"),"Working state must not clear draft");
  check("Initial prompt".equals(ledger.textFor("chat-a"))&&ledger.attachmentsFor("chat-a").size()==1,"Working receipt retains submitted text and attachments");
  // Simulate attaching an extra file and switching to chat-b before op-1 finishes as 'done'.
  AttachmentSpec.Item extraDoc=AttachmentSpec.validate("extra.txt","text/plain","EXTRA".getBytes(StandardCharsets.UTF_8),1,docItem.size);
  ledger.attachmentsFor("chat-a").add(extraDoc);
  check(ledger.applyTerminalState("op-1","done"),"Done state clears submitted operation");
  check(ledger.textFor("chat-a").isEmpty(),"Done clears unchanged submitted text in submitted chat");
  check(ledger.attachmentsFor("chat-a").size()==1&&ledger.attachmentsFor("chat-a").get(0)==extraDoc,"Done removes only submitted attachments and keeps later edits");
  check("Other chat draft".equals(ledger.textFor("chat-b"))&&ledger.attachmentsFor("chat-b").size()==1,"Done preserves drafts in other chats");
  // Edited text in submitted chat is preserved when 'done' arrives.
  ledger.setText("chat-a","First text");
  ledger.beginSubmit("op-2","chat-a","First text",List.of());
  ledger.setText("chat-a","Edited while sending");
  ledger.applyTerminalState("op-2","done");
  check("Edited while sending".equals(ledger.textFor("chat-a")),"Done preserves edited composer text");
  // Uncertain / failed / not-submitted preserve both text and attachments.
  for(String errState:List.of("uncertain","failed")){
   ledger.setText("chat-a","Retryable");
   ledger.attachmentsFor("chat-a").add(docItem);
   ledger.beginSubmit("op-"+errState,"chat-a","Retryable",List.of(docItem));
   check(!ledger.applyTerminalState("op-"+errState,errState),errState+" state does not clear");
   check("Retryable".equals(ledger.textFor("chat-a"))&&ledger.attachmentsFor("chat-a").contains(docItem),errState+" preserves text and attachments");
   ledger.attachmentsFor("chat-a").clear();
  }
  ledger.setText("chat-a","Bad req");
  ledger.attachmentsFor("chat-a").add(docItem);
  ledger.beginSubmit("op-400","chat-a","Bad req",List.of(docItem));
  ledger.cancelNotSubmitted("op-400");
  check("Bad req".equals(ledger.textFor("chat-a"))&&ledger.attachmentsFor("chat-a").contains(docItem),"400 cancel preserves text and attachments");

  System.out.println("Android transport tests passed: HKDF, AES-GCM, invalid links, exact scopes, identical fallback packets, authenticated receipts, persisted routes, valid/mismatched/expired TLS pins, attachment validation, draft retention & encrypted payload roundtrip");
 }
}
