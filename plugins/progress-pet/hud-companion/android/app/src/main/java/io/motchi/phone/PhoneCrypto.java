package io.motchi.phone;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** The shared phone envelope. Credentials never enter URLs or relay plaintext. */
final class PhoneCrypto {
 private PhoneCrypto() {}
 static String encode(byte[] value){return Base64.getUrlEncoder().withoutPadding().encodeToString(value);}
 static byte[] decode(String value,int maximum) throws GeneralSecurityException {
  if(value==null||value.length()>maximum*2L||!value.matches("[A-Za-z0-9_-]*"))throw new GeneralSecurityException("Invalid encrypted message.");
  try{byte[] decoded=Base64.getUrlDecoder().decode(value);if(decoded.length>maximum||!encode(decoded).equals(value))throw new GeneralSecurityException("Invalid encrypted message.");return decoded;}catch(IllegalArgumentException e){throw new GeneralSecurityException("Invalid encrypted message.");}
 }
 static byte[] derive(byte[] key,String direction) throws GeneralSecurityException {
  if(key.length!=32||!(direction.equals("request")||direction.equals("response")))throw new GeneralSecurityException("Invalid phone key.");
  Mac mac=Mac.getInstance("HmacSHA256");mac.init(new SecretKeySpec("motchi-phone-v1".getBytes(StandardCharsets.UTF_8),"HmacSHA256"));
  byte[] prk=mac.doFinal(key);mac.init(new SecretKeySpec(prk,"HmacSHA256"));mac.update(direction.getBytes(StandardCharsets.UTF_8));return mac.doFinal(new byte[]{1});
 }
 private static byte[] crypt(int mode,byte[] key,byte[] nonce,byte[] value,String aad,String direction) throws GeneralSecurityException {
  if(nonce.length!=12||value.length>3000000)throw new GeneralSecurityException("Invalid encrypted message.");
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(mode,new SecretKeySpec(derive(key,direction),"AES"),new GCMParameterSpec(128,nonce));cipher.updateAAD(aad.getBytes(StandardCharsets.UTF_8));return cipher.doFinal(value);
 }
 static byte[] seal(byte[] key,byte[] nonce,byte[] value,String aad,String direction) throws GeneralSecurityException {return crypt(Cipher.ENCRYPT_MODE,key,nonce,value,aad,direction);}
 static byte[] open(byte[] key,byte[] nonce,byte[] value,String aad,String direction) throws GeneralSecurityException {return crypt(Cipher.DECRYPT_MODE,key,nonce,value,aad,direction);}
}
