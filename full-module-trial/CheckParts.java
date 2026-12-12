package kr.reader.unified;
import java.io.*;
import java.util.zip.*;
public final class CheckParts {
    public static void main(String[] args)throws Exception {
        try(ZipFile z=new ZipFile(args[0])){
            for(String owner:new String[]{"millie","willa"}){
                String base="assets/modules/"+owner+"/";
                try(BufferedReader list=new BufferedReader(new InputStreamReader(z.getInputStream(z.getEntry(base+"parts.tsv")),"UTF-8"))){
                    String line;
                    while((line=list.readLine())!=null){
                        String[] r=line.split("\t");
                        if(z.getEntry(base+r[0]+".idx")==null)continue;
                        File f=SharedParts.stage(z,base+r[0],new File(args[1],owner),r[0],r[1]);
                        System.out.println(owner+" "+f.getName()+" "+f.length()+" "+r[1]);
                    }
                }
            }
        }
    }
}
