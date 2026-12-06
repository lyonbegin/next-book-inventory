package kr.hitel.kyoboresourceprobe;
public final class Probe extends android.app.Activity {
 @Override public void onCreate(android.os.Bundle state) {
 super.onCreate(state);
 try {
 android.content.res.Resources res=getResources();
 java.io.BufferedReader br=new java.io.BufferedReader(new java.io.InputStreamReader(getAssets().open("resource-index.tsv"),java.nio.charset.StandardCharsets.UTF_8));
 int[] good={0,0},bad={0,0},mismatch={0,0};String line;
 while((line=br.readLine())!=null){
 String[] x=line.split("\\t",3); int id=(int)Long.parseLong(x[0],16);int i=((id>>>24)==127)?0:1;
 try {String t=res.getResourceTypeName(id);String n=res.getResourceEntryName(id);if(t.equals(x[1])&&n.equals(x[2]))good[i]++;else mismatch[i]++;}catch(android.content.res.Resources.NotFoundException e){bad[i]++;}
 }
 br.close();
 android.util.Log.i("KY_RES_PROBE","STORE matched="+good[0]+" notFound="+bad[0]+" mismatch="+mismatch[0]);
 android.util.Log.i("KY_RES_PROBE","EBOOK matched="+good[1]+" notFound="+bad[1]+" mismatch="+mismatch[1]);
 android.util.Log.i("KY_RES_PROBE","RESULT="+(good[0]==3972&&good[1]==12093&&bad[0]+bad[1]+mismatch[0]+mismatch[1]==0?"PASS":"FAIL"));
 }catch(Throwable e){android.util.Log.e("KY_RES_PROBE","FAILED",e);}finally{finish();}
 }
}