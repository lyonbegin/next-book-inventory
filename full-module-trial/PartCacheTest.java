package kr.reader.unified;
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
public class PartCacheTest {
 public static void main(String[] args) throws Exception {
  Path dir=Files.createTempDirectory("part-cache-test-");
  byte[] payload="verified module payload".getBytes("UTF-8");
  String hash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(payload));
  AtomicInteger writes=new AtomicInteger();
  SharedParts.PartWriter writer=out->{writes.incrementAndGet();out.write(payload);};
  File part=SharedParts.stageVerified(dir.toFile(),"test.apk",payload.length,hash,writer);
  if(!Arrays.equals(Files.readAllBytes(part.toPath()),payload)||writes.get()!=1)throw new AssertionError("first write");
  SharedParts.stageVerified(dir.toFile(),"test.apk",payload.length,hash,writer);
  if(writes.get()!=1)throw new AssertionError("valid cache should be reused");
  part.setWritable(true);Files.write(part.toPath(),new byte[payload.length]);
  SharedParts.stageVerified(dir.toFile(),"test.apk",payload.length,hash,writer);
  if(!Arrays.equals(Files.readAllBytes(part.toPath()),payload)||writes.get()!=2)throw new AssertionError("repair");
  part.setWritable(true);Files.write(part.toPath(),new byte[]{1});
  try{SharedParts.stageVerified(dir.toFile(),"test.apk",payload.length,hash,out->out.write(new byte[]{2}));throw new AssertionError("bad payload accepted");}
  catch(IOException expected){}
  if(!Arrays.equals(Files.readAllBytes(part.toPath()),new byte[]{1}))throw new AssertionError("unverified cache replacement");
  Files.delete(part.toPath());Files.delete(dir);
  System.out.println("PASS: initial stage, cache reuse, corrupt cache repair, rejection of invalid replacement");
 }
}
