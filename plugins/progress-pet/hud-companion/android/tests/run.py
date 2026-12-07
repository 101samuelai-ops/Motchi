#!/usr/bin/env python3
"""Run pure-JVM transport tests; no Android device, pairing or live host required."""
import argparse,pathlib,subprocess,tempfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--java-home',type=pathlib.Path,required=True)
p.add_argument('--json-jar',type=pathlib.Path,required=True)
a=p.parse_args();root=pathlib.Path(__file__).resolve().parents[1]
sources=root/'app/src/main/java/io/motchi/phone'
with tempfile.TemporaryDirectory(prefix='motchi-android-test-') as folder:
 for name,start in [('valid','-1d'),('expired','-3d')]:
  subprocess.run([str(a.java_home/'bin/keytool'),'-genkeypair','-alias','fixture','-keyalg','RSA','-keysize','2048','-keystore',folder+'/'+name+'.p12','-storetype','PKCS12','-storepass','fixture-password','-dname','CN=Motchi','-startdate',start,'-validity','2'],check=True,capture_output=True)
 subprocess.run([str(a.java_home/'bin/javac'),'--release','17','-cp',str(a.json_jar),'-d',folder,*[str(sources/name) for name in ('PhoneCrypto.java','PairingLink.java','SecureTransport.java','AttachmentSpec.java')],str(root/'tests/TransportTests.java')],check=True)
 subprocess.run([str(a.java_home/'bin/java'),'-ea','-cp',folder+':'+str(a.json_jar),'io.motchi.phone.TransportTests',folder],check=True)
