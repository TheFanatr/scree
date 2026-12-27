#include <VideoToolbox/VideoToolbox.h>
#include <CoreVideo/CoreVideo.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int errors, count;
static FILE *out;
static const uint8_t start[4]={0,0,0,1};
static void put(const uint8_t *p,size_t n){ if(fwrite(start,1,4,out)!=4||fwrite(p,1,n,out)!=n)errors++; }
static void cb(void *unused,void *idx,OSStatus status,VTEncodeInfoFlags flags,CMSampleBufferRef sample){
 (void)unused;
 if(status||!sample||(flags&kVTEncodeInfo_FrameDropped)){fprintf(stderr,"callback status=%d flags=%u\n",(int)status,(unsigned)flags);errors++;return;}
 const uint8_t *p;size_t n,total;int width;
 CMFormatDescriptionRef f=CMSampleBufferGetFormatDescription(sample);
 if(CMVideoFormatDescriptionGetH264ParameterSetAtIndex(f,0,&p,&n,&total,&width)||n<4||width!=4){errors++;return;}
 printf("frame=%ld sps_count=%zu profile=%u constraints=%02x level=%u avcc_length=%d nals=",(long)(intptr_t)idx,total,p[1],p[2],p[3],width);
 for(size_t i=0;i<total;i++){
  if(CMVideoFormatDescriptionGetH264ParameterSetAtIndex(f,i,&p,&n,NULL,NULL)||!n){errors++;return;} put(p,n);printf("%u:%zu,",p[0]&31,n);
 }
 CMBlockBufferRef b=CMSampleBufferGetDataBuffer(sample);
 size_t len=CMBlockBufferGetDataLength(b);
 uint8_t data[65536];if(len>sizeof(data)||CMBlockBufferCopyDataBytes(b,0,len,data)){errors++;return;}
 size_t i=0,idr=0;
 while(i+4<=len){n=((uint32_t)data[i]<<24)|((uint32_t)data[i+1]<<16)|((uint32_t)data[i+2]<<8)|data[i+3];i+=4;
  if(!n||n>len-i){errors++;return;} unsigned t=data[i]&31;idr+=(t==5);printf("%u:%zu,",t,n);put(&data[i],n);i+=n;
 }
 printf(" sample_bytes=%zu idr=%zu\n",len,idr);if(i!=len||idr!=1)errors++;count++;
}
#define CK(e) do{OSStatus s=(e);if(s){fprintf(stderr,"%s=%d\n",#e,(int)s);return 2;}}while(0)
int main(void){
 const int W=128,H=96;
 const void *keys[]={kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder};
 const void *values[]={kCFBooleanTrue};
 CFDictionaryRef spec=CFDictionaryCreate(NULL,keys,values,1,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
 VTCompressionSessionRef vt=NULL;
 CK(VTCompressionSessionCreate(NULL,W,H,kCMVideoCodecType_H264,spec,NULL,NULL,cb,NULL,&vt));
 CFRelease(spec);
 CK(VTSessionSetProperty(vt,kVTCompressionPropertyKey_ProfileLevel,kVTProfileLevel_H264_Main_AutoLevel));
 CK(VTSessionSetProperty(vt,kVTCompressionPropertyKey_RealTime,kCFBooleanTrue));
 CK(VTSessionSetProperty(vt,kVTCompressionPropertyKey_AllowFrameReordering,kCFBooleanFalse));
 CK(VTCompressionSessionPrepareToEncodeFrames(vt));
 CFBooleanRef hw=NULL;CK(VTSessionCopyProperty(vt,kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder,NULL,&hw));
 int yes=hw&&CFBooleanGetValue(hw);if(hw)CFRelease(hw);
 printf("hardware=%d codec=avc1 input=420v dims=%dx%d requested=Main_AutoLevel\n",yes,W,H);
 if(!yes||!(out=fopen("generated-witness.h264","wb")))return 3;
 const void *key[]={kVTEncodeFrameOptionKey_ForceKeyFrame}; const void *val[]={kCFBooleanTrue};
 CFDictionaryRef frameopts=CFDictionaryCreate(NULL,key,val,1,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
 int codes[]={3,6,9};
 for(int j=0;j<3;j++){
  CVPixelBufferRef px=NULL;CK(CVPixelBufferCreate(NULL,W,H,kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,NULL,&px));
  CK(CVPixelBufferLockBaseAddress(px,0));
  unsigned char *y=CVPixelBufferGetBaseAddressOfPlane(px,0), *uv=CVPixelBufferGetBaseAddressOfPlane(px,1);
  size_t ys=CVPixelBufferGetBytesPerRowOfPlane(px,0),us=CVPixelBufferGetBytesPerRowOfPlane(px,1);
  memset(y,100,ys*H);memset(uv,128,us*(H/2));
  for(int i=0;i<34;i++){
   int x=i<32?16+i%8*12:16+(i-32)*12, v=i<32?24+i/8*12:12;
   int bit=i<32?(__builtin_popcount((unsigned)(codes[j]&i))&1):i-32;
   for(int k=0;k<10;k++)memset(y+(v+k)*ys+x,bit?210:35,10);
  }
  CK(CVPixelBufferUnlockBaseAddress(px,0));
  CK(VTCompressionSessionEncodeFrame(vt,px,CMTimeMake(j,30),CMTimeMake(1,30),frameopts,(void*)(intptr_t)codes[j],NULL));
  CFRelease(px);
 }
 CK(VTCompressionSessionCompleteFrames(vt,kCMTimeInvalid));
 VTCompressionSessionInvalidate(vt);CFRelease(vt);CFRelease(frameopts);
 if(fclose(out))errors++;
 printf("frames=%d errors=%d\n",count,errors);return errors||count!=3;
}
