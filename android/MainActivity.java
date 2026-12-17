package app.orbitlab.player;

import android.app.Activity;
import android.content.*;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.database.Cursor;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.AtomicFile;
import android.view.*;
import android.webkit.*;
import android.widget.FrameLayout;
import android.window.OnBackInvokedDispatcher;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

public final class MainActivity extends Activity {
    private static final String HOST="orbitlab.local";
    private static final int PICK=52, READ=Intent.FLAG_GRANT_READ_URI_PERMISSION;
    private final ExecutorService scanner=Executors.newSingleThreadExecutor();
    private volatile JSONObject library;
    private AtomicFile cache;
    private WebView web;
    private boolean busy;
    private volatile boolean locked;
    private volatile boolean immersive;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if(Build.VERSION.SDK_INT>=33){
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT,this::handleBack);
        }
        cache=new AtomicFile(new File(getFilesDir(),"catalog-v1.json"));
        FrameLayout frame=new FrameLayout(this);
        frame.setBackgroundColor(0xff101225);
        if(Build.VERSION.SDK_INT>=35){
            frame.setOnApplyWindowInsetsListener((v,insets)->{
                android.graphics.Insets pad=insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(pad.left,pad.top,pad.right,pad.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        web=new WebView(this);
        frame.addView(web);
        setContentView(frame);
        web.setBackgroundColor(0xff101225);
        web.setKeepScreenOn(true);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web.addJavascriptInterface(new Bridge(),"OrbitAndroid");
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req){
                Uri u=req.getUrl();
                if("https".equals(u.getScheme())&&HOST.equals(u.getAuthority())&&"GET".equals(req.getMethod())){
                    try{return serve(u.getPath().substring(1));}catch(Exception ignored){}
                }
                return new WebResourceResponse("text/plain","utf-8",404,"Not Found",null,new ByteArrayInputStream(new byte[0]));
            }
        });
        web.loadUrl("https://"+HOST+"/index.html");
    }
    private synchronized JSONObject catalog(){
        if(library==null){
            try{library=new JSONObject(new String(cache.readFully(),StandardCharsets.UTF_8));}
            catch(Exception missing){library=new JSONObject();}
        }
        return library;
    }
    private static String mime(String ext){
        if(ext.equals("wasm"))return "application/wasm";
        if(ext.equals("js"))return "application/javascript";
        if(ext.equals("css"))return "text/css";
        if(ext.equals("html"))return "text/html";
        if(ext.equals("json"))return "application/json";
        String value=MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext.toLowerCase(Locale.ROOT));
        return value==null?"application/octet-stream":value;
    }
    private static WebResourceResponse response(String mime,InputStream stream) throws IOException {
        if(stream==null)throw new FileNotFoundException();
        return new WebResourceResponse(mime,null,200,"OK",Collections.singletonMap("Cache-Control","no-store"),stream);
    }
    private InputStream document(Uri tree,String id)throws IOException {
        InputStream in=getContentResolver().openInputStream(DocumentsContract.buildDocumentUriUsingTree(tree,id));
        if(in==null)throw new FileNotFoundException();
        return in;
    }
    private WebResourceResponse serve(String path)throws Exception {
        if(path.contains("..")||path.contains("\\")||path.startsWith("/"))throw new FileNotFoundException();
        if(path.equals("catalog")){
            JSONArray items=catalog().optJSONArray("entries");
            String json=items==null?"[]":items.toString();
            return response("application/json",new ByteArrayInputStream(json.getBytes(StandardCharsets.UTF_8)));
        }
        // Resolve an integer against the persisted index, never accept a URI from the page.
        if(path.matches("(jacket|home-cover|audio|cover|chart|extra)/[0-9]+")){
            String[] parts=path.split("/");
            JSONObject db=catalog(),entry=db.getJSONArray("entries").getJSONObject(Integer.parseInt(parts[1]));
            String field=parts[0],ext="txt";
            if(field.equals("audio"))ext=entry.getString("format");
            else if(!field.equals("chart")&&!field.equals("extra")){
                field="art";ext=entry.getString("artExt");
            }
            return response(mime(ext),document(Uri.parse(db.getString("tree")),entry.getString(field)));
        }
        return response(mime(Library.ext(path)),getAssets().open(path));
    }
    public final class Bridge {
        @JavascriptInterface public void setLock(boolean on){locked=on;}
        @JavascriptInterface public void rotate(){runOnUiThread(()->{
            boolean landscape=getResources().getConfiguration().orientation
                ==Configuration.ORIENTATION_LANDSCAPE;
            setRequestedOrientation(landscape?ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                :ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
        });}
        @JavascriptInterface public void setImmersive(boolean on){runOnUiThread(()->{immersive=on;immersion(on);});}
        @JavascriptInterface public void selectFolder(){runOnUiThread(()->{
            if(busy)return;
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
            i.addFlags(READ|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION|Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
            i.putExtra(Intent.EXTRA_LOCAL_ONLY,true);
            try{startActivityForResult(i,PICK);}
            catch(ActivityNotFoundException e){finishScan("手机没有可用的系统文件选择器",false);}
        });}
        @JavascriptInterface public void refresh(){runOnUiThread(()->{
            String old=catalog().optString("tree");
            if(old.isEmpty())selectFolder();else scan(Uri.parse(old),false);
        });}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=PICK)return;
        if(result!=RESULT_OK||data==null||data.getData()==null){finishScan("",false);return;}
        scan(data.getData(),true);
    }
    private void notifyPage(String code){
        runOnUiThread(()->{if(web!=null)web.evaluateJavascript(code,null);});
    }
    private void finishScan(String error,boolean updated){
        runOnUiThread(()->{
            busy=false;
            notifyPage("window.folderDone?.("+JSONObject.quote(error)+","+updated+")");
        });
    }
    private void release(Uri tree){
        try{getContentResolver().releasePersistableUriPermission(tree,READ);}catch(Exception ignored){}
    }
    private void scan(Uri tree,boolean fresh){
        if(busy)return;
        busy=true;
        notifyPage("window.folderProgress?.(0)");
        scanner.execute(()->{
            String old=catalog().optString("tree");
            boolean changed=!tree.toString().equals(old);
            try{
                if(fresh)getContentResolver().takePersistableUriPermission(tree,READ);
                String root=DocumentsContract.getTreeDocumentId(tree);
                String name=tree.getLastPathSegment();
                try(Cursor c=getContentResolver().query(DocumentsContract.buildDocumentUriUsingTree(tree,root),
                        new String[]{Document.COLUMN_DISPLAY_NAME},null,null,null)){
                    if(c!=null&&c.moveToFirst())name=c.getString(0);
                }
                JSONArray entries=Library.scan(new Library.Provider(){
                    public InputStream open(String id)throws IOException{return document(tree,id);}
                    public void progress(int n){notifyPage("window.folderProgress?.("+n+")");}
                    public List<Library.Item> list(String id)throws IOException{
                        List<Library.Item> items=new ArrayList<>();
                        Uri uri=DocumentsContract.buildChildDocumentsUriUsingTree(tree,id);
                        String[] cols={Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,
                            Document.COLUMN_MIME_TYPE,Document.COLUMN_LAST_MODIFIED};
                        try(Cursor c=getContentResolver().query(uri,cols,null,null,null)){
                            if(c==null)throw new FileNotFoundException();
                            while(c.moveToNext())if(!c.isNull(0)&&!c.isNull(1))
                                items.add(new Library.Item(c.getString(0),c.getString(1),
                                    Document.MIME_TYPE_DIR.equals(c.getString(2)),c.getLong(3)));
                        }
                        return items;
                    }
                },root,name);
                JSONObject next=new JSONObject().put("tree",tree.toString()).put("entries",entries);
                FileOutputStream out=cache.startWrite();
                try{
                    out.write(next.toString().getBytes(StandardCharsets.UTF_8));
                    cache.finishWrite(out);
                }catch(IOException e){cache.failWrite(out);throw e;}
                library=next;
                if(changed&&!old.isEmpty())release(Uri.parse(old));
                finishScan("",true);
            }catch(Exception e){
                if(changed)release(tree);
                String reason=e.getClass()==IOException.class?e.getMessage():null;
                finishScan(reason==null?"曲库读取失败，请重新选择文件夹并允许访问":reason,false);
            }
        });
    }
    private void handleBack(){
        if(locked)return;
        web.evaluateJavascript("window.orbitBack?.() || false",handled->{
            if(!"true".equals(handled))moveTaskToBack(true);
        });
    }
    @Override public void onBackPressed(){handleBack();}
    @Override public void onWindowFocusChanged(boolean hasFocus){
        super.onWindowFocusChanged(hasFocus);
        if(hasFocus&&immersive)immersion(true);
    }
    @Override public void onConfigurationChanged(Configuration config){
        super.onConfigurationChanged(config);
        if(immersive)immersion(true);
    }
    private void immersion(boolean on){
        if(Build.VERSION.SDK_INT>=30){
            WindowInsetsController c=getWindow().getInsetsController();
            if(c==null)return;
            if(on){
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                c.hide(WindowInsets.Type.statusBars()|WindowInsets.Type.navigationBars());
            }else c.show(WindowInsets.Type.statusBars()|WindowInsets.Type.navigationBars());
        }else{
            getWindow().getDecorView().setSystemUiVisibility(on
                ?View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                :0);
        }
    }
    @Override protected void onDestroy(){
        scanner.shutdownNow();
        if(web!=null){web.destroy();web=null;}
        super.onDestroy();
    }
}
