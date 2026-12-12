package io.motchi.phone;
import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.speech.*;
import android.speech.tts.TextToSpeech;
import android.view.View;
import android.widget.*;
import org.json.*;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** Encrypted direct/relay client. Explicit send; no model credentials on the phone. */
public class MainActivity extends Activity implements RecognitionListener {
 private final ExecutorService io=Executors.newSingleThreadExecutor();
 private final Handler handler=new Handler(Looper.getMainLooper());
 private static final int REQ_PICK_PHOTOS = 201;
 private static final int REQ_PICK_FILES = 202;
 private EditText pairingLink,input;private TextView status,history,receipt,attachmentError;private Spinner chats;private Button talk,attachBtn;
 private LinearLayout questions,attachmentStrip;private final List<JSONObject> targets=new ArrayList<>();
 private final Map<String,String> discussion=new HashMap<>();
 private final Map<String,List<AttachmentSpec.Item>> draftAttachments=new HashMap<>();
 private final Map<String,String> draftTexts=new HashMap<>();
 private String currentDraftKey="";
 private JSONObject state=new JSONObject();private String operation="",lastReply="",operationKind="",operationSelection="";
 private List<AttachmentSpec.Item> pendingAttachments=new ArrayList<>();
 private String pendingText;
 private volatile PairingLink connection;private final SecureTransport transport=new SecureTransport();
 private boolean visible=false,polling=false,recognizing=false,ttsReady=false,pairing=false;private SpeechRecognizer speech;private TextToSpeech tts;
 private final Runnable stopSpeech=()->{if(recognizing&&speech!=null)speech.stopListening();};
 private final Runnable tick=new Runnable(){public void run(){if(visible){refresh();handler.postDelayed(this,5000);}}};
 private TextView label(LinearLayout box,String text,int size){TextView v=new TextView(this);v.setText(text);v.setTextSize(size);v.setPadding(0,12,0,8);box.addView(v);return v;}
 private Button button(LinearLayout box,String text,Runnable action){Button v=new Button(this);v.setText(text);box.addView(v);v.setOnClickListener(w->action.run());return v;}
 @Override public void onCreate(Bundle saved){super.onCreate(saved);
  ScrollView scroll=new ScrollView(this);LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(24,32,24,40);scroll.addView(box);setContentView(scroll);
  if(Build.VERSION.SDK_INT>=21)scroll.setOnApplyWindowInsetsListener((v,insets)->{box.setPadding(24,32+insets.getSystemWindowInsetTop(),24,40+insets.getSystemWindowInsetBottom());return insets;});
  label(box,"Motchi",30);status=label(box,"Your Mac stays in charge",14);receipt=label(box,"",14);receipt.setTextIsSelectable(true);
  pairingLink=new EditText(this);pairingLink.setHint("Paste Motchi pairing link");pairingLink.setSingleLine();pairingLink.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);box.addView(pairingLink);
  String savedConnection=SecretStore.read(this,"connection");
  if(!savedConnection.isEmpty()){try{connection=PairingLink.restore(savedConnection);}catch(Exception error){status.setText("Saved connection needs a new pairing link. Your pending receipts and drafts are kept.");}}
  else if(!SecretStore.read(this).isEmpty())status.setText("Earlier pairing is kept. Create a new encrypted phone link in Motchi on your Mac.");
  button(box,"Review pairing link",this::pair);
  button(box,"Scan with phone camera",()->{try{startActivity(new Intent(android.provider.MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA));}catch(android.content.ActivityNotFoundException error){status.setText("Open your phone camera, scan Motchi's pairing QR code, then choose this app. You can also paste its link here.");}});
  button(box,"Disconnect this phone",()->{if(!operation.isEmpty()||pairing){status.setText("Keep the connection until pending delivery is resolved. Access can be revoked on the Mac.");return;}try{SecretStore.save(this,"connection","");connection=null;}catch(Exception error){status.setText("Could not save disconnect. Try again.");return;}state=new JSONObject();targets.clear();history.setText("");questions.removeAllViews();status.setText("Disconnected. Revoke the device in Mac settings to invalidate its credential.");});
  label(box,"Agent & chat",16);chats=new Spinner(this);box.addView(chats);chats.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){public void onItemSelected(android.widget.AdapterView<?> p,View v,int n,long id){saveCurrentDraft();renderChat();}public void onNothingSelected(android.widget.AdapterView<?> p){}});
  history=label(box,"Connect to read replies and questions.",15);history.setTextIsSelectable(true);questions=new LinearLayout(this);questions.setOrientation(LinearLayout.VERTICAL);box.addView(questions);
  attachmentError=label(box,"",13);attachmentError.setVisibility(View.GONE);
  attachmentStrip=new LinearLayout(this);attachmentStrip.setOrientation(LinearLayout.VERTICAL);attachmentStrip.setVisibility(View.GONE);box.addView(attachmentStrip);
  input=new EditText(this);input.setHint("Speak or type, review, then send");input.setMinLines(3);input.setGravity(android.view.Gravity.TOP);box.addView(input);String savedDraft=SecretStore.read(this,"draft");input.setText(savedDraft);draftTexts.put("",savedDraft);
  attachBtn=button(box,"+ Attach photo or file",this::openAttachmentChooser);
  talk=button(box,"Talk · on-device",this::talk);button(box,"Send to agent / start new chat",()->confirm("send",null));button(box,"Ask Motchi about this chat",()->confirm("discuss",null));
  button(box,"Read latest reply aloud",()->{if(ttsReady&&!lastReply.isEmpty())tts.speak(lastReply,TextToSpeech.QUEUE_FLUSH,null,"motchi-reply");else status.setText("No reply or offline voice available yet.");});
  button(box,"Model limits",()->new AlertDialog.Builder(this).setTitle("Reported limits").setMessage(state.optString("limits","Unavailable")).setPositiveButton("Close",null).show());
  button(box,"Updates from Motchi",()->{JSONArray rows=state.optJSONArray("notices");StringBuilder text=new StringBuilder();if(rows!=null)for(int i=rows.length()-1;i>=0&&i>=rows.length()-20;i--){JSONObject r=rows.optJSONObject(i);if(r!=null)text.append(r.optString("agentName")).append(" · ").append(r.optString("title")).append("\n").append(r.optString("message")).append("\n\n");}new AlertDialog.Builder(this).setTitle("Updates from Motchi").setMessage(text.length()>0?text.toString():"No updates yet.").setPositiveButton("Close",null).show();});
  label(box,"Keep this app open for updates. Speech stays on-device; no cloud fallback. Tool approvals keep their original owner on the Mac.",12);
  operation=getPreferences(0).getString("operation","");operationKind=getPreferences(0).getString("operationKind","");operationSelection=getPreferences(0).getString("operationSelection","");
  receivePairingIntent(getIntent());
  tts=new TextToSpeech(this,result->{if(result==TextToSpeech.SUCCESS){for(android.speech.tts.Voice voice:tts.getVoices()){if(!voice.isNetworkConnectionRequired()&&voice.getLocale().getLanguage().equals(Locale.getDefault().getLanguage())){tts.setVoice(voice);tts.setSpeechRate(.95f);ttsReady=true;break;}}}});
 }
 @Override protected void onNewIntent(Intent intent){super.onNewIntent(intent);setIntent(intent);receivePairingIntent(intent);}
 private void receivePairingIntent(Intent intent){if(intent==null||intent.getData()==null)return;String value=intent.getData().toString();try{PairingLink.parse(value);pairingLink.setText(value);status.setText("Pairing link received. Review its Mac, relay and access before pairing.");}catch(Exception error){status.setText("Invalid pairing link. Create a fresh link on your Mac.");}}
 private JSONObject request(String path,JSONObject body) throws Exception {PairingLink route=connection;if(route==null)throw new IOException("Pair this phone first.");return transport.request(route,body==null?"GET":"POST",path,body);}
 private void pair(){
  if(pairing)return;if(!operation.isEmpty()){status.setText("A delivery is still pending. Resolve its original receipt on the Mac before changing connection.");return;}
  final PairingLink invitation;try{invitation=PairingLink.parse(pairingLink.getText().toString());}catch(Exception error){status.setText("Invalid pairing link. Paste the complete link shown on your Mac.");return;}
  new AlertDialog.Builder(this).setTitle("Pair with this Mac?").setMessage(invitation.summary()).setNegativeButton("Keep reviewing",null).setPositiveButton("Pair",(dialog,which)->{
   if(pairing||!operation.isEmpty())return;pairing=true;status.setText("Pairing securely…");
   io.execute(()->{try{
    JSONObject response=transport.request(invitation,"POST","/api/pair",new JSONObject().put("name",Build.MODEL));
    PairingLink paired=invitation.paired(response);SecretStore.save(this,"connection",paired.toJson().toString());connection=paired;
    handler.post(()->{pairing=false;pairingLink.setText("");status.setText(paired.scope.equals("control")?"Phone conversation connected":"Read-only status connected");refresh();});
   }catch(Exception error){handler.post(()->{pairing=false;status.setText("Pairing not confirmed. Existing connection and receipts are kept. If this link was consumed, create a new link on your Mac. "+error.getMessage());});}});
  }).show();
 }
  private String selected(){int index=chats.getSelectedItemPosition();return index>=0&&index<targets.size()?targets.get(index).optString("id"):"";}
 private List<AttachmentSpec.Item> attachmentsFor(String key){return draftAttachments.computeIfAbsent(key==null?"":key,k->new ArrayList<>());}
 private void saveCurrentDraft(){draftTexts.put(currentDraftKey,input.getText().toString());}
 private void renderAttachmentStrip(){
  attachmentStrip.removeAllViews();
  List<AttachmentSpec.Item> items=attachmentsFor(currentDraftKey);
  attachmentStrip.setVisibility(items.isEmpty()?View.GONE:View.VISIBLE);
  for(AttachmentSpec.Item item:items){
   LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.HORIZONTAL);row.setPadding(0,6,0,6);
   if(item.image){
    ImageView thumb=new ImageView(this);thumb.setLayoutParams(new LinearLayout.LayoutParams(96,96));thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
    BitmapFactory.Options opts=new BitmapFactory.Options();opts.inSampleSize=4;
    Bitmap bmp=BitmapFactory.decodeByteArray(item.rawBytes,0,item.rawBytes.length,opts);
    if(bmp!=null)thumb.setImageBitmap(bmp);
    row.addView(thumb);
   }
   TextView name=new TextView(this);name.setText("  "+item.name+" ("+Math.max(1,item.size/1024)+" KB)  ");
   LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,LinearLayout.LayoutParams.WRAP_CONTENT,1f);name.setLayoutParams(lp);
   Button remove=new Button(this);remove.setText("Remove");
   remove.setOnClickListener(w->{attachmentsFor(currentDraftKey).remove(item);attachmentError.setVisibility(View.GONE);renderAttachmentStrip();});
   row.addView(name);row.addView(remove);attachmentStrip.addView(row);
  }
 }
 private void openAttachmentChooser(){
  if(pairing||connection==null){status.setText("Pair with the Mac first.");return;}
  if(!connection.scope.equals("control")){status.setText("This phone has read-only status access.");return;}
  new AlertDialog.Builder(this).setTitle("Attach to message").setItems(new CharSequence[]{"Photos & library","Files"},(d,which)->{
   if(which==0){
    Intent i;
    if(Build.VERSION.SDK_INT>=33){
     i=new Intent(MediaStore.ACTION_PICK_IMAGES).putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX,AttachmentSpec.MAX_ATTACHMENTS);
    }else{
     i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
    }
    startActivityForResult(i,REQ_PICK_PHOTOS);
   }else{
    Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true).putExtra(Intent.EXTRA_MIME_TYPES,AttachmentSpec.PICKER_MIMES);
    startActivityForResult(i,REQ_PICK_FILES);
   }
  }).show();
 }
 @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){
  super.onActivityResult(requestCode,resultCode,data);
  if(resultCode!=RESULT_OK||data==null||(requestCode!=REQ_PICK_PHOTOS&&requestCode!=REQ_PICK_FILES))return;
  List<Uri> uris=new ArrayList<>();
  ClipData clip=data.getClipData();
  if(clip!=null){for(int i=0;i<clip.getItemCount();i++){Uri u=clip.getItemAt(i).getUri();if(u!=null)uris.add(u);}}
  else if(data.getData()!=null)uris.add(data.getData());
  if(uris.isEmpty())return;
  final String destKey=currentDraftKey;
  io.execute(()->{
   List<AttachmentSpec.Item> existing=new ArrayList<>(attachmentsFor(destKey));
   List<AttachmentSpec.Item> added=new ArrayList<>();
   StringBuilder errs=new StringBuilder();
   for(Uri uri:uris){
    try{
     String name=queryDisplayName(uri);
     String mime=getContentResolver().getType(uri);
     byte[] bytes=readUriBytes(uri,8_000_000);
     if(AttachmentSpec.isImageCandidate(name,mime)&&bytes.length>1_150_000){
      bytes=downscaleImage(bytes);mime="image/jpeg";
     }
     AttachmentSpec.Item item=AttachmentSpec.validate(name,mime,bytes,existing.size()+added.size(),AttachmentSpec.totalBytes(existing)+AttachmentSpec.totalBytes(added));
     added.add(item);
    }catch(Exception e){if(errs.length()>0)errs.append(" ");errs.append(e.getMessage());}
   }
   handler.post(()->{
    attachmentsFor(destKey).addAll(added);
    if(errs.length()>0){attachmentError.setText(errs.toString());attachmentError.setVisibility(View.VISIBLE);}
    else attachmentError.setVisibility(View.GONE);
    if(destKey.equals(currentDraftKey))renderAttachmentStrip();
   });
  });
 }
 private String queryDisplayName(Uri uri){
  try(Cursor c=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
   if(c!=null&&c.moveToFirst()){int idx=c.getColumnIndex(OpenableColumns.DISPLAY_NAME);if(idx>=0)return c.getString(idx);}
  }catch(Exception ignored){}
  return uri.getLastPathSegment()!=null?uri.getLastPathSegment():"attachment";
 }
 private byte[] readUriBytes(Uri uri,int maxBytes) throws IOException {
  try(InputStream in=getContentResolver().openInputStream(uri)){
   if(in==null)throw new IOException("Could not open selected file.");
   ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[8192];int n;
   while((n=in.read(buf))!=-1){if(out.size()+n>maxBytes)throw new IOException("Selected file is too large.");out.write(buf,0,n);}
   return out.toByteArray();
  }
 }
 private byte[] downscaleImage(byte[] raw) throws IOException {
  Bitmap bmp=BitmapFactory.decodeByteArray(raw,0,raw.length);
  if(bmp==null)throw new IOException("Unreadable image.");
  int w=bmp.getWidth(),h=bmp.getHeight();
  float scale=Math.min(1f,1600f/Math.max(1,Math.max(w,h)));
  Bitmap scaled=scale<1f?Bitmap.createScaledBitmap(bmp,Math.max(1,Math.round(w*scale)),Math.max(1,Math.round(h*scale)),true):bmp;
  ByteArrayOutputStream out=new ByteArrayOutputStream();scaled.compress(Bitmap.CompressFormat.JPEG,84,out);
  if(scaled!=bmp)scaled.recycle();bmp.recycle();
  return out.toByteArray();
 }
 private void refresh(){if(connection==null||polling||pairing)return;polling=true;final String pendingOperation=operation;io.execute(()->{try{boolean readOnly=connection.scope.equals("status");JSONObject next=request(readOnly?"/api/status":"/api/control",null);JSONObject result=pendingOperation.isEmpty()?null:request("/api/result?operation="+pendingOperation,null);handler.post(()->{state=next;renderTargets();if(readOnly)renderStatus(next);status.setText((readOnly?"Mac connected · Read-only status":"Mac connected")+" · "+new Date().toLocaleString());if(result!=null&&pendingOperation.equals(operation)){status.setText(result.optString("state"));JSONObject answer=result.optJSONObject("result");if(answer!=null){receipt.setText(answer.optString("text"));if(operationKind.equals("discuss")){discussion.put(operationSelection,answer.optString("text"));renderChat();}}if(!"working".equals(result.optString("state"))){if("done".equals(result.optString("state"))){if(pendingText!=null){saveCurrentDraft();if(pendingText.equals(draftTexts.getOrDefault(operationSelection,"").trim())){draftTexts.remove(operationSelection);if(operationSelection.equals(currentDraftKey))input.setText("");}}attachmentsFor(operationSelection).removeAll(pendingAttachments);renderAttachmentStrip();}pendingAttachments.clear();pendingText=null;operation="";getPreferences(0).edit().remove("operation").apply();}}});}catch(Exception e){handler.post(()->status.setText("Disconnected · "+e.getMessage()+(!operation.isEmpty()?" · delivery remains pending; do not resend":"")));}finally{handler.post(()->polling=false);}});}
 private void renderStatus(JSONObject next){StringBuilder text=new StringBuilder("Read-only project status\n");JSONArray projects=next.optJSONArray("projects");if(projects!=null)for(int i=0;i<projects.length();i++){JSONObject project=projects.optJSONObject(i);if(project==null)continue;JSONObject progress=project.optJSONObject("progress");text.append("\n").append(project.optString("name","Project")).append(" · ");if(progress!=null&&progress.optBoolean("known"))text.append(progress.optInt("completed")).append("/").append(progress.optInt("total"));else text.append("Progress unavailable");if(project.optBoolean("needsInput"))text.append(" · Needs attention on Mac");}history.setText(text.toString());}
 private void renderTargets(){String selected=selected();targets.clear();List<String> labels=new ArrayList<>();try{targets.add(new JSONObject().put("id","").put("agent","Motchi").put("title","General chat").put("status","Ask Motchi across projects or with photos and documents."));labels.add("Motchi · General chat");}catch(JSONException ignored){}JSONArray rows=state.optJSONArray("chats");if(rows!=null)for(int i=0;i<rows.length();i++){JSONObject r=rows.optJSONObject(i);if(r!=null){targets.add(r);labels.add(r.optString("agent")+" · "+r.optString("title"));}}rows=state.optJSONArray("starts");if(rows!=null)for(int i=0;i<rows.length();i++){JSONObject r=rows.optJSONObject(i);if(r!=null){targets.add(r);labels.add("New "+r.optString("client")+" chat · "+r.optString("title"));}}if(!selected.isEmpty()&&targets.stream().noneMatch(r->r.optString("id").equals(selected))){try{targets.add(new JSONObject().put("id",selected).put("status","This previous destination is unavailable. Choose a chat explicitly."));labels.add("Previous destination unavailable");}catch(JSONException ignored){}}ArrayAdapter<String> a=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,labels);a.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);chats.setAdapter(a);for(int i=0;i<targets.size();i++)if(targets.get(i).optString("id").equals(selected))chats.setSelection(i);renderChat();}
 private void renderChat(){questions.removeAllViews();int i=chats.getSelectedItemPosition();if(i<0||i>=targets.size())return;JSONObject chat=targets.get(i),reply=chat.optJSONObject("reply");String nextKey=chat.optString("id");if(!nextKey.equals(currentDraftKey)){currentDraftKey=nextKey;input.setText(draftTexts.getOrDefault(currentDraftKey,""));renderAttachmentStrip();}lastReply=reply==null?"":reply.optString("text");String context=discussion.getOrDefault(chat.optString("id"),"");history.setText((context.isEmpty()?"":"Motchi · "+context+"\n\n")+(lastReply.isEmpty()?chat.optString("status","New task destination"):lastReply));if(lastReply.isEmpty())lastReply=context;JSONArray rows=chat.optJSONArray("questions");if(rows!=null)for(int j=0;j<rows.length();j++){JSONObject q=rows.optJSONObject(j);if(q==null)continue;label(questions,q.optString("question"),15);JSONArray options=q.optJSONArray("options");if(options!=null)for(int k=0;k<options.length();k++){String choice=options.optString(k);button(questions,choice,()->input.setText(choice));}Button answer=button(questions,"Reply to this question",()->confirm("answer",q.optString("id")));answer.setEnabled(q.optBoolean("canReply"));}if(chat.optBoolean("needsNativeApproval"))label(questions,"A tool approval is waiting with its original owner on the Mac.",14);}
 private void confirm(String kind,String question){if(pairing||connection==null){status.setText("Pair with the Mac first.");return;}if(!connection.scope.equals("control")){status.setText("This phone has read-only status access. Create a conversation pairing link on the Mac to send messages.");return;}if(!operation.isEmpty()){status.setText("A delivery is still pending. Refresh before sending another.");return;}String selection=selected(),text=input.getText().toString().trim();List<AttachmentSpec.Item> atts=new ArrayList<>(attachmentsFor(selection));if((!kind.equals("discuss")&&selection.isEmpty())||(text.isEmpty()&&atts.isEmpty())||text.length()>3000){status.setText(kind.equals("discuss")?"Enter 1–3,000 characters or attach a file/photo.":"Choose an agent chat and enter text or attach a document.");return;}String action=kind.equals("send")&&selection.startsWith("new:")?"start":kind;if(selection.startsWith("new:")&&!action.equals("start")){status.setText("Choose an existing chat for this action.");return;}if(!action.equals("discuss")&&atts.stream().anyMatch(x->x.image)){status.setText("Image attachments require Ask Motchi. Text and document files can be sent to agents.");return;}StringBuilder preview=new StringBuilder();if(!text.isEmpty())preview.append(text);if(!atts.isEmpty()){if(preview.length()>0)preview.append("\n\n");preview.append("Attachments (").append(atts.size()).append("): ");for(int k=0;k<atts.size();k++){if(k>0)preview.append(", ");preview.append(atts.get(k).name);}}new AlertDialog.Builder(this).setTitle(action.equals("start")?"Start this new chat?":action.equals("answer")?"Submit this answer?":action.equals("discuss")?"Ask Motchi?":"Send to this agent?").setMessage(chats.getSelectedItem()+"\n\n"+preview).setNegativeButton("Keep editing",null).setPositiveButton("Send",(d,w)->submit(action,question,selection,text,atts)).show();}
 private void submit(String kind,String question,String selection,String text,List<AttachmentSpec.Item> atts){operation=UUID.randomUUID().toString();operationKind=kind;operationSelection=selection;pendingAttachments=new ArrayList<>(atts);pendingText=text;String id=operation;getPreferences(0).edit().putString("operation",id).putString("operationKind",kind).putString("operationSelection",selection).apply();status.setText("Sending…");io.execute(()->{try{JSONObject body=new JSONObject().put("operation",id).put("kind",kind).put("text",text).put("selection",selection);if(question!=null)body.put("questionId",question);if(!atts.isEmpty())body.put("attachments",AttachmentSpec.toWireArray(atts));JSONObject result=request("/api/control",body);handler.post(()->{status.setText(result.optString("state"));refresh();});}catch(Exception e){handler.post(()->{if(e instanceof SecureTransport.ApiError&&((SecureTransport.ApiError)e).status==400){pendingAttachments.clear();pendingText=null;operation="";getPreferences(0).edit().remove("operation").apply();status.setText("Not submitted · "+e.getMessage());}else status.setText("Delivery not confirmed. Your text and attachments stay here. Do not resend; check the chat. "+e.getMessage());});}});}
 private void talk(){if(recognizing){speech.stopListening();return;}if(Build.VERSION.SDK_INT<31||!SpeechRecognizer.isOnDeviceRecognitionAvailable(this)){status.setText("On-device speech is unavailable. Install an offline recognition language in Android settings, or type.");return;}if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},7);return;}tts.stop();speech=SpeechRecognizer.createOnDeviceSpeechRecognizer(this);speech.setRecognitionListener(this);Intent intent=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM).putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS,true).putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true);recognizing=true;talk.setText("Finish speaking");speech.startListening(intent);handler.postDelayed(stopSpeech,60000);}
 private void stopped(){handler.removeCallbacks(stopSpeech);recognizing=false;talk.setText("Talk · on-device");if(speech!=null){speech.destroy();speech=null;}}
 public void onReadyForSpeech(Bundle b){status.setText("Listening locally… Tap Finish when ready.");}public void onBeginningOfSpeech(){}public void onRmsChanged(float f){}public void onBufferReceived(byte[] b){}public void onEndOfSpeech(){status.setText("Preparing transcript…");}public void onError(int e){stopped();status.setText("Speech could not finish ("+e+"). Type or try again; nothing was sent.");}public void onResults(Bundle b){ArrayList<String> values=b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);if(values!=null&&!values.isEmpty())input.setText(values.get(0));stopped();status.setText("Review your transcript, then choose Send or Reply.");}public void onPartialResults(Bundle b){ArrayList<String> values=b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);if(values!=null&&!values.isEmpty())status.setText(values.get(0));}public void onEvent(int e,Bundle b){}
 @Override protected void onResume(){super.onResume();visible=true;handler.post(tick);}
 @Override protected void onPause(){visible=false;handler.removeCallbacks(tick);if(speech!=null){speech.cancel();stopped();}if(tts!=null)tts.stop();try{SecretStore.save(this,"draft",input.getText().toString());}catch(Exception ignored){}super.onPause();}
 @Override protected void onDestroy(){handler.removeCallbacksAndMessages(null);if(speech!=null)speech.destroy();if(tts!=null)tts.shutdown();io.shutdown();super.onDestroy();}
}
