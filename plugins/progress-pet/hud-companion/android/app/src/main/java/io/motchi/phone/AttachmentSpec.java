package io.motchi.phone;

import java.util.*;
import org.json.*;

/** Pure-JVM validation and wire formatting for encrypted phone attachments. */
final class AttachmentSpec {
 static final int MAX_ATTACHMENTS = 4;
 static final int MAX_FILE_BYTES = 1_500_000;
 static final int MAX_TOTAL_BYTES = 1_500_000;

 private static final Set<String> IMAGE_EXTS = Set.of(".png", ".jpg", ".jpeg", ".webp", ".gif");
 private static final Set<String> DOC_EXTS = Set.of(
  ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml",
  ".toml", ".ini", ".cfg", ".conf", ".xml", ".html", ".htm", ".css", ".js", ".mjs",
  ".cjs", ".ts", ".tsx", ".jsx", ".py", ".rs", ".swift", ".java", ".kt", ".go",
  ".c", ".h", ".cpp", ".hpp", ".sh", ".zsh", ".sql", ".log", ".svg",
  ".docx", ".xlsx", ".pptx", ".odt", ".rtf", ".doc", ".pdf"
 );
 static final String[] PICKER_MIMES = new String[]{
  "image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.oasis.opendocument.text",
  "application/rtf", "text/rtf", "application/msword",
  "text/plain", "text/markdown", "text/csv", "application/json", "text/xml", "text/html", "*/*"
 };

 static final class Item {
  final String id;
  final String name;
  final String mime;
  final boolean image;
  final int size;
  final String base64Data;
  final byte[] rawBytes;

  Item(String id, String name, String mime, boolean image, byte[] rawBytes) {
   this.id = id;
   this.name = name;
   this.mime = mime;
   this.image = image;
   this.size = rawBytes.length;
   this.rawBytes = rawBytes;
   this.base64Data = Base64.getEncoder().encodeToString(rawBytes);
  }

  JSONObject toWireJson() throws JSONException {
   return new JSONObject().put("id", id).put("name", name).put("mime", mime).put("data", base64Data);
  }
 }

 private AttachmentSpec() {}

 static String sanitizeName(String raw) {
  String text = raw == null ? "attachment" : raw.replace('\\', '/');
  int slash = text.lastIndexOf('/');
  if (slash >= 0) text = text.substring(slash + 1);
  text = text.replaceAll("[\\x00-\\x1f\\x7f]+", "").trim();
  if (text.isEmpty() || ".".equals(text) || "..".equals(text)) text = "attachment";
  return text.length() > 160 ? text.substring(0, 160) : text;
 }

 static String ext(String name) {
  int idx = name.lastIndexOf('.');
  return idx >= 0 ? name.substring(idx).toLowerCase(Locale.ROOT) : "";
 }

 static String detectImageMime(byte[] bytes) {
  if (bytes.length >= 24 && bytes[0] == (byte) 0x89 && bytes[1] == 'P' && bytes[2] == 'N' && bytes[3] == 'G') return "image/png";
  if (bytes.length >= 6 && bytes[0] == 'G' && bytes[1] == 'I' && bytes[2] == 'F') return "image/gif";
  if (bytes.length >= 12 && bytes[0] == 'R' && bytes[1] == 'I' && bytes[2] == 'F' && bytes[3] == 'F'
      && bytes[8] == 'W' && bytes[9] == 'E' && bytes[10] == 'B' && bytes[11] == 'P') return "image/webp";
  if (bytes.length >= 4 && bytes[0] == (byte) 0xFF && bytes[1] == (byte) 0xD8) return "image/jpeg";
  return null;
 }

 static boolean isImageCandidate(String name, String declaredMime) {
  String mime = declaredMime == null ? "" : declaredMime.toLowerCase(Locale.ROOT);
  String e = ext(name);
  if (".svg".equals(e) || "image/svg+xml".equals(mime)) return false;
  return IMAGE_EXTS.contains(e) || ("image/png".equals(mime) || "image/jpeg".equals(mime) || "image/webp".equals(mime) || "image/gif".equals(mime));
 }

 static boolean isAllowedFormat(String name, String declaredMime, byte[] bytes) {
  String mime = declaredMime == null ? "" : declaredMime.toLowerCase(Locale.ROOT);
  String e = ext(name);
  if (!".svg".equals(e) && !"image/svg+xml".equals(mime) && detectImageMime(bytes) != null) return true;
  if (IMAGE_EXTS.contains(e)) return false;
  return DOC_EXTS.contains(e) || "application/pdf".equals(mime) || mime.startsWith("text/") || "application/json".equals(mime);
 }

 static Item validate(String rawName, String declaredMime, byte[] rawBytes, int currentCount, int currentTotalBytes) {
  if (currentCount >= MAX_ATTACHMENTS) throw new IllegalArgumentException("Attach up to 4 items per message.");
  String name = sanitizeName(rawName);
  if (rawBytes == null || rawBytes.length == 0) throw new IllegalArgumentException(name + " is empty.");
  if (rawBytes.length > MAX_FILE_BYTES) throw new IllegalArgumentException(name + " exceeds the 1.5 MB limit.");
  if (currentTotalBytes + rawBytes.length > MAX_TOTAL_BYTES) throw new IllegalArgumentException("Total attachments exceed the 1.5 MB encrypted limit.");
  if (!isAllowedFormat(name, declaredMime, rawBytes)) throw new IllegalArgumentException("Unsupported format: " + name);
  String detectedImg = (".svg".equals(ext(name)) || "image/svg+xml".equalsIgnoreCase(declaredMime)) ? null : detectImageMime(rawBytes);
  boolean isImg = detectedImg != null;
  String mime = isImg ? detectedImg : (declaredMime != null && !declaredMime.isEmpty() ? declaredMime : (".pdf".equals(ext(name)) ? "application/pdf" : "text/plain"));
  return new Item(UUID.randomUUID().toString(), name, mime, isImg, rawBytes);
 }

 static int totalBytes(List<Item> items) {
  int sum = 0;
  for (Item item : items) sum += item.size;
  return sum;
 }

 static JSONArray toWireArray(List<Item> items) throws JSONException {
  JSONArray arr = new JSONArray();
  for (Item item : items) arr.put(item.toWireJson());
  return arr;
 }

 /** Per-chat composer text & attachment ledger with completion-only clearing of submitted items. */
 static final class DraftLedger {
  private final Map<String, String> texts = new HashMap<>();
  private final Map<String, List<Item>> attachments = new HashMap<>();
  private String pendingOperation = "";
  private String pendingSelection = "";
  private String pendingRawText = "";
  private List<Item> pendingItems = new ArrayList<>();

  private static String norm(String key) {
   return key == null ? "" : key;
  }

  String textFor(String key) {
   return texts.getOrDefault(norm(key), "");
  }

  void setText(String key, String value) {
   texts.put(norm(key), value == null ? "" : value);
  }

  List<Item> attachmentsFor(String key) {
   return attachments.computeIfAbsent(norm(key), k -> new ArrayList<>());
  }

  void beginSubmit(String operationId, String selection, String rawText, List<Item> submittedItems) {
   pendingOperation = norm(operationId);
   pendingSelection = norm(selection);
   pendingRawText = rawText == null ? "" : rawText;
   pendingItems = submittedItems == null ? new ArrayList<>() : new ArrayList<>(submittedItems);
  }

  void cancelNotSubmitted(String operationId) {
   if (norm(operationId).equals(pendingOperation)) {
    pendingOperation = "";
    pendingSelection = "";
    pendingRawText = "";
    pendingItems.clear();
   }
  }

  boolean applyTerminalState(String operationId, String state) {
   if (!norm(operationId).equals(pendingOperation)) return false;
   if ("working".equals(state)) return false;
   boolean clearedDone = "done".equals(state);
   if (clearedDone) {
    if (!pendingItems.isEmpty()) {
     attachmentsFor(pendingSelection).removeAll(pendingItems);
    }
    String current = textFor(pendingSelection);
    if (current.equals(pendingRawText) || (!pendingRawText.trim().isEmpty() && current.trim().equals(pendingRawText.trim()))) {
     texts.put(pendingSelection, "");
    }
   }
   pendingOperation = "";
   pendingSelection = "";
   pendingRawText = "";
   pendingItems.clear();
   return clearedDone;
  }
 }
}
