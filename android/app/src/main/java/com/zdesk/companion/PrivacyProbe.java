package com.zdesk.companion;

import android.util.Base64;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.cert.X509Certificate;
import javax.net.ssl.*;

/** One explicitly requested, bounded HTTPS diagnostic. No system proxy or VPN changes. */
final class PrivacyProbe {
 private static final String TARGET="ipinfo.io";
 private static final int LIMIT=16384;
 private static void write(OutputStream out,String s)throws IOException{out.write(s.getBytes(StandardCharsets.US_ASCII));out.flush();}
 private static String line(InputStream in)throws IOException{
  ByteArrayOutputStream b=new ByteArrayOutputStream();int c;
  while((c=in.read())!=-1){if(c==10)return b.toString("US-ASCII").trim();if(b.size()>=4096)throw new IOException("Response line too long");b.write(c);}
  throw new EOFException("Connection closed");
 }
 private static int octet(InputStream in)throws IOException{int n=in.read();if(n<0)throw new EOFException();return n;}
 private static void skip(InputStream in,int n)throws IOException{while(n-->0)octet(in);}
 static String run(boolean socks,String user,String password)throws Exception{
  String host=socks?"geo.iproyal.com":"geo.iproyal.com";int port=socks?32325:12321;
  long start=android.os.SystemClock.elapsedRealtime();
  try(Socket raw=new Socket()){
   raw.connect(new InetSocketAddress(host,port),10000);raw.setSoTimeout(10000);
   InputStream in=raw.getInputStream();OutputStream out=raw.getOutputStream();
   if(socks){
    byte[] u=user.getBytes(StandardCharsets.UTF_8),p=password.getBytes(StandardCharsets.UTF_8);
    if(u.length==0||u.length>255||p.length==0||p.length>255)throw new IOException("SOCKS credentials must be 1–255 bytes");
    out.write(new byte[]{5,1,2});out.flush();if(octet(in)!=5||octet(in)!=2)throw new IOException("SOCKS authentication unavailable");
    out.write(1);out.write(u.length);out.write(u);out.write(p.length);out.write(p);out.flush();
    if(octet(in)!=1||octet(in)!=0)throw new IOException("Proxy authentication failed");
    byte[] h=TARGET.getBytes(StandardCharsets.US_ASCII);out.write(new byte[]{5,1,0,3,(byte)h.length});out.write(h);out.write(new byte[]{1,(byte)187});out.flush();
    if(octet(in)!=5||octet(in)!=0)throw new IOException("SOCKS connection failed");octet(in);int kind=octet(in);if(kind==1)skip(in,4);else if(kind==4)skip(in,16);else if(kind==3)skip(in,octet(in));else throw new IOException("Invalid SOCKS reply");skip(in,2);
   }else{
    String auth=Base64.encodeToString((user+":"+password).getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP);
    write(out,"CONNECT "+TARGET+":443 HTTP/1.1\r\nHost: "+TARGET+":443\r\nProxy-Authorization: Basic "+auth+"\r\n\r\n");
    String response=line(in);if(!response.matches("HTTP/1\\.[01] 200(?: .*)?"))throw new IOException("HTTP proxy tunnel rejected");
    int count=0;while(!line(in).isEmpty())if(++count>64)throw new IOException("Too many proxy headers");
   }
   SSLSocketFactory factory=(SSLSocketFactory)SSLSocketFactory.getDefault();
   try(SSLSocket tls=(SSLSocket)factory.createSocket(raw,TARGET,443,true)){
    tls.setSoTimeout(10000);SSLParameters params=tls.getSSLParameters();params.setEndpointIdentificationAlgorithm("HTTPS");tls.setSSLParameters(params);tls.startHandshake();
    if(!HttpsURLConnection.getDefaultHostnameVerifier().verify(TARGET,tls.getSession()))throw new SSLPeerUnverifiedException("Hostname mismatch");
    X509Certificate leaf=(X509Certificate)tls.getSession().getPeerCertificates()[0];
    write(tls.getOutputStream(),"GET /json HTTP/1.0\r\nHost: "+TARGET+"\r\nAccept: application/json\r\nConnection: close\r\n\r\n");
    InputStream response=tls.getInputStream();String status=line(response);int headers=0;while(!line(response).isEmpty())if(++headers>64)throw new IOException("Too many response headers");
    ByteArrayOutputStream body=new ByteArrayOutputStream();byte[] buf=new byte[1024];int n;while((n=response.read(buf))!=-1){if(body.size()+n>LIMIT)throw new IOException("Diagnostic response too large");body.write(buf,0,n);}
    if(!status.matches("HTTP/1\\.[01] 200(?: .*)?"))throw new IOException("Diagnostic endpoint returned non-200");
    org.json.JSONObject j=new org.json.JSONObject(body.toString("UTF-8"));
    return "Proxy HTTPS verified • "+(android.os.SystemClock.elapsedRealtime()-start)+" ms\nExit IP: "+j.optString("ip","Unavailable")+"\nLocation: "+j.optString("city")+" "+j.optString("region")+" "+j.optString("country")+"\nTLS: "+tls.getSession().getProtocol()+"\nCertificate issuer: "+leaf.getIssuerX500Principal().getName()+"\nCertificate expires: "+leaf.getNotAfter()+"\nResponse body: "+body.size()+" bytes (excludes transport overhead)";
   }
  }
 }
}
