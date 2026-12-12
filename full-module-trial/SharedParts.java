package kr.reader.unified;
import java.io.*;
import java.util.zip.*;
import java.security.MessageDigest;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

/** Assemble a signed module from private bytes and ordinary resource files in the host. */
final class SharedParts {
    private static void copy(InputStream in, OutputStream out, long length, byte[] buf) throws IOException {
        if(length<0)throw new IOException("Negative segment");
        while(length>0){
            int n=in.read(buf,0,(int)Math.min(buf.length,length));
            if(n<=0)throw new EOFException("Truncated segment");
            out.write(buf,0,n);
            length-=n;
        }
    }
    static void write(ZipFile host, String prefix, OutputStream out) throws IOException {
        byte[] buf=new byte[65536];
        try(InputStream bin=host.getInputStream(host.getEntry(prefix+".bin"));
            BufferedReader index=new BufferedReader(new InputStreamReader(host.getInputStream(host.getEntry(prefix+".idx")),"UTF-8"))){
            String line;
            while((line=index.readLine())!=null) {
                String[] row=line.split("\t",-1);
                if(row.length!=2)throw new IOException("Segment format");
                copy(bin,out,Long.parseLong(row[0]),buf);
                if(row[1].isEmpty())continue;
                if(!row[1].startsWith("res/")||row[1].contains(".."))throw new IOException("Invalid resource");
                ZipEntry e=host.getEntry(row[1]);
                if(e==null)throw new IOException("Missing shared file "+row[1]);
                try(InputStream resource=host.getInputStream(e)){copy(resource,out,e.getSize(),buf);}
            }
            if(bin.read()!=-1)throw new IOException("Trailing bytes");
        }
    }
    static void check(File file,String expected) throws Exception {
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)){
            byte[] buf=new byte[131072];
            int n;
            while((n=in.read(buf))!=-1)d.update(buf,0,n);
        }
        if(!new java.math.BigInteger(1,d.digest()).equals(new java.math.BigInteger(expected,16)))throw new IOException("Wrong digest "+file.getName());
    }
    interface PartWriter { void write(OutputStream out) throws Exception; }
    private static boolean valid(File file,long length,String hash) {
        if(!file.isFile()||(length>=0&&file.length()!=length))return false;
        try {check(file,hash);return true;}
        catch(Exception e){return false;}
    }
    static File stageVerified(File dir,String leaf,long length,String hash,PartWriter writer)throws Exception{
        if(!dir.isDirectory()&&!dir.mkdirs()&&!dir.isDirectory())throw new IOException("Module directory");
        File target=new File(dir,leaf);
        if(valid(target,length,hash)){
            if(!target.setReadOnly())throw new IOException("Read-only code required");
            return target;
        }
        File temp=File.createTempFile("shared-",".tmp",dir);
        try {
            try(FileOutputStream stream=new FileOutputStream(temp)){
                if(!temp.setReadOnly())throw new IOException("Read-only code required");
                writer.write(stream);
                stream.getFD().sync();
            }
            if(!valid(temp,length,hash))throw new IOException("Invalid staged part "+leaf);
            // Replace only the module's own cache, after verifying the complete new payload.
            Files.move(temp.toPath(),target.toPath(),StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
            return target;
        }finally{temp.delete();}
    }
    static File stage(ZipFile host,String prefix,File dir,String leaf,String hash)throws Exception{
        return stageVerified(dir,leaf,-1,hash,out->write(host,prefix,out));
    }
}
