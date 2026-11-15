#!/usr/bin/env python3
"""Build Motchi Phone without changing the calendar APK or its signing identity."""
import argparse,json,os,secrets,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--create-key',action='store_true');p.add_argument('--output',type=Path);p.add_argument('--offline',action='store_true');p.add_argument('--aapt2',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parent;private=Path.home()/'Library/Application Support/Mochi/android-phone/signing';config=private/'release.json'
if a.create_key and not config.exists():
 private.mkdir(parents=True,exist_ok=True,mode=0o700);password=secrets.token_urlsafe(32);key=private/'motchi-phone.jks'
 subprocess.run([str(Path(os.environ['JAVA_HOME'])/'bin/keytool'),'-genkeypair','-keystore',str(key),'-storepass:env','MOTCHI_PHONE_PASSWORD','-keypass:env','MOTCHI_PHONE_PASSWORD','-alias','motchi-phone','-keyalg','RSA','-keysize','3072','-validity','10000','-dname','CN=Motchi Phone local development'],env={**os.environ,'MOTCHI_PHONE_PASSWORD':password},check=True)
 key.chmod(0o600);config.write_text(json.dumps({'file':str(key),'password':password}));config.chmod(0o600)
if not config.exists():p.error('Use --create-key for the first local release. Back up the private signing key for updates.')
c=json.loads(config.read_text());env={**os.environ,'MOTCHI_PHONE_SIGNING_FILE':c['file'],'MOTCHI_PHONE_SIGNING_PASSWORD':c['password']}
cmd=[str(root/'gradlew'),'-p',str(root),'assembleRelease','lintRelease','--console=plain']
if a.offline:cmd.append('--offline')
if a.aapt2:cmd.append('-Pandroid.aapt2FromMavenOverride='+str(a.aapt2.resolve()))
subprocess.run(cmd,env=env,check=True)
apk=root/'app/build/outputs/apk/release/app-release.apk'
if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(apk,a.output);apk=a.output
print('Signed phone APK:',apk)
