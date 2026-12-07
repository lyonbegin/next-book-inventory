package kr.hitel.isolation;
import android.app.Application;
import android.content.Context;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.util.List;
import java.util.Set;

public final class CapsuleRuntime {
    private CapsuleRuntime() {}
    public static final class Part {
        public final String filename, sha256;
        public Part(String filename, String sha256) {
            if (!filename.matches("[A-Za-z0-9_.-]+\\.apk") || !sha256.matches("[0-9a-f]{64}"))
                throw new IllegalArgumentException("Invalid pinned part");
            this.filename = filename;
            this.sha256 = sha256;
        }
    }
    public static OwnedDexClassLoader open(Context context, String owner,
            List<Part> parts, Set<String> classes) throws Exception {
        if (!owner.equals("store") && !owner.equals("ebook"))
            throw new IllegalArgumentException("Unknown owner");
        String expectedProcess = context.getPackageName() + ":" + owner;
        if (!expectedProcess.equals(Application.getProcessName()))
            throw new IllegalStateException("Wrong process; expected " + expectedProcess);
        if (parts.isEmpty() || classes.isEmpty()) throw new IllegalArgumentException("Empty capsule");
        File root = new File(context.getFilesDir(), "capsules/" + owner).getCanonicalFile();
        StringBuilder dexPath = new StringBuilder();
        for (Part p : parts) {
            File apk = new File(root, p.filename).getCanonicalFile();
            if (!root.equals(apk.getParentFile()) || !apk.isFile())
                throw new IOException("Missing/escaped capsule part");
            if (!apk.setReadOnly()) throw new IOException("Cannot make code read-only");
            if (!sha256(apk).equals(p.sha256)) throw new IOException("APK hash mismatch");
            if (dexPath.length() > 0) dexPath.append(File.pathSeparator);
            dexPath.append(apk.getAbsolutePath());
        }
        File optimized = new File(context.getCodeCacheDir(), "capsules/" + owner);
        if (!optimized.isDirectory() && !optimized.mkdirs()) throw new IOException("Code cache unavailable");
        return new OwnedDexClassLoader(dexPath.toString(), optimized.getAbsolutePath(), null, classes);
    }
    private static String sha256(File file) throws Exception {
        MessageDigest d = MessageDigest.getInstance("SHA-256");
        try (FileInputStream in = new FileInputStream(file)) {
            byte[] b = new byte[65536]; int n;
            while ((n = in.read(b)) != -1) d.update(b, 0, n);
        }
        StringBuilder s = new StringBuilder();
        for (byte b : d.digest()) s.append(String.format("%02x", b & 255));
        return s.toString();
    }
}
