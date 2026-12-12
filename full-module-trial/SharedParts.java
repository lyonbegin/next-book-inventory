package kr.reader.unified;
import java.io.*;
import java.util.zip.*;
import java.security.MessageDigest;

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
    static File stage(ZipFile host,String prefix,File dir,String leaf,String hash)throws Exception{
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Module directory");
        File target=new File(dir,leaf);
        if(!target.exists()){
            File temp=File.createTempFile("shared-",".tmp",dir);
            try {
                try(FileOutputStream stream=new FileOutputStream(temp)){
                    if(!temp.setReadOnly())throw new IOException("Read-only code required");
                    write(host,prefix,stream);
                    stream.getFD().sync();
                }
                check(temp,hash);
                if(!temp.renameTo(target))throw new IOException("Cannot publish verified part");
            }finally{temp.delete();}
        }else check(target,hash);
        return target;
    }
}
