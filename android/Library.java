package app.orbitlab.player;

import java.io.*;
import java.util.*;
import java.util.regex.*;
import org.json.*;

// The provider owns document IDs. Never infer paths from them or use filenames as IDs.
final class Library {
    static final class Item {
        final String id, name;
        final boolean directory;
        final long modified;
        Item(String id, String name, boolean directory, long modified) {
            this.id=id; this.name=name; this.directory=directory; this.modified=modified;
        }
    }
    interface Provider {
        List<Item> list(String id) throws IOException;
        InputStream open(String id) throws IOException;
        void progress(int count);
    }

    static final String[] MUSIC={"flac","ogg","mp3","wav","opus","oga","m4a","aac","webm"};
    static final String[] IMAGES={"png","jpg","jpeg","webp"};
    static final Pattern FIELD=Pattern.compile("^&([\\w]+)\\s*=(.*)$");
    static final Pattern LEVEL=Pattern.compile("inote_[0-9]+");
    static String ext(String name) {
        return name.substring(name.lastIndexOf('.')+1).toLowerCase(Locale.ROOT);
    }
    static Item match(Map<String,Item> files,String[] stems,String[] formats) {
        for(String stem:stems) for(String fmt:formats) {
            Item item=files.get(stem.toLowerCase(Locale.ROOT)+"."+fmt);
            if(item!=null)return item;
        }
        return null;
    }
    static Item audio(Map<String,Item> files,String name) {
        Item result=match(files,new String[]{"track","maidata",name},MUSIC);
        if(result!=null)return result;
        for(Item f:files.values())if(Arrays.asList(MUSIC).contains(ext(f.name))){
            if(result!=null)return null;
            result=f;
        }
        return result;
    }

    // Keep only metadata and non-empty difficulty numbers during the directory scan.
    static Map<String,String> fields(InputStream stream) throws IOException {
        Map<String,String> meta=new HashMap<>();
        try(BufferedReader input=new BufferedReader(new InputStreamReader(stream,"UTF-8"))){
            String key="",line;
            while((line=input.readLine())!=null){
                int comment=line.indexOf("||");
                if(comment>=0)line=line.substring(0,comment);
                if(line.startsWith("\ufeff"))line=line.substring(1);
                line=line.trim();
                if(line.isEmpty())continue;
                if(line.startsWith("&")){
                    Matcher m=FIELD.matcher(line);
                    if(m.matches()){
                        key=m.group(1).toLowerCase(Locale.ROOT);
                        meta.remove(key);
                        line=m.group(2).trim();
                    }
                }
                if(!key.isEmpty()&&!line.isEmpty()){
                    meta.put(key,key.startsWith("inote_")?"1":line);
                    key="";
                }
            }
        }
        return meta;
    }
    static void levels(Map<String,String> fields, JSONObject ratings,JSONObject designers) throws JSONException {
        for(String k:fields.keySet())if(LEVEL.matcher(k).matches()){
            String level=k.substring(6);
            ratings.put(level,fields.getOrDefault("lv_"+level,"?"));
            designers.put(level,fields.getOrDefault("des_"+level,fields.getOrDefault("des","")));
        }
    }
    static JSONArray scan(Provider p,String root,String rootName)throws IOException,JSONException {
        ArrayDeque<Item> queue=new ArrayDeque<>();
        Set<String> seen=new HashSet<>();
        queue.add(new Item(root,rootName,true,0));
        JSONArray result=new JSONArray();
        int unreadable=0;
        while(!queue.isEmpty()){
            if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
            Item folder=queue.remove();
            if(!seen.add(folder.id))continue;
            try{
                Map<String,Item> files=new HashMap<>();
                List<Item> dirs=new ArrayList<>();
                for(Item item:p.list(folder.id)){
                    if(item.directory)dirs.add(item);
                    else files.put(item.name.toLowerCase(Locale.ROOT),item);
                }
                Item chart=files.get("maidata.txt"),extra=null;
                for(Item d:dirs){
                    if(chart!=null&&"extra-charts".equalsIgnoreCase(d.name)){
                        for(Item f:p.list(d.id))if(!f.directory&&"maidata.txt".equalsIgnoreCase(f.name))extra=f;
                    }else queue.add(d);
                }
                if(chart==null)continue;
                Map<String,String> data=fields(p.open(chart.id));
                JSONObject ratings=new JSONObject(),designers=new JSONObject();
                if(extra!=null)levels(fields(p.open(extra.id)),ratings,designers);
                levels(data,ratings,designers);
                if(ratings.length()==0)continue;
                Item track=audio(files,folder.name);
                Item art=match(files,new String[]{"bg","maidata","cover","jacket"},IMAGES);
                JSONObject entry=new JSONObject().put("id",result.length()).put("folder",folder.name)
                    .put("title",data.getOrDefault("title",folder.name)).put("artist",data.getOrDefault("artist",""))
                    .put("version",data.getOrDefault("version","")).put("added",chart.modified)
                    .put("ratings",ratings).put("designers",designers).put("chart",chart.id)
                    .put("cover",art!=null).put("format",track==null?"":ext(track.name).toUpperCase(Locale.ROOT));
                if(art!=null)entry.put("art",art.id).put("artExt",ext(art.name));
                if(track!=null)entry.put("audio",track.id);
                if(extra!=null)entry.put("extra",extra.id);
                result.put(entry);
                if(result.length()%20==0)p.progress(result.length());
            }catch(IOException|SecurityException e){
                if(folder.id.equals(root))throw e;
                unreadable++;
            }
        }
        if(result.length()==0)throw new IOException(unreadable>0?"无法读取谱面，请重新授权文件夹":"未找到可用的 maidata.txt，请选含有歌曲子目录的文件夹");
        return result;
    }
}
