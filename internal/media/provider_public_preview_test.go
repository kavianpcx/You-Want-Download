package media

import (
 "context"
 "io"
 "net/http"
 "strings"
 "testing"
)

func TestOfficialPublicProviderPreviews(t *testing.T) {
 cases := []struct{ name,input,host,path,canonical,provider,source string }{
  {"SoundCloud","https://soundcloud.com/creator/track?secret_token=do-not-send","soundcloud.com","/oembed","https://soundcloud.com/creator/track","SoundCloud","soundcloud"},
  {"Vimeo","https://vimeo.com/123456?tracking=discard","vimeo.com","/api/oembed.json","https://vimeo.com/123456","Vimeo","vimeo"},
  {"TikTok","https://www.tiktok.com/@creator/video/1234567890123456789?tracking=discard","www.tiktok.com","/oembed","https://www.tiktok.com/@creator/video/1234567890123456789","TikTok","tiktok"},
 }
 for _, tc := range cases {t.Run(tc.name,func(t *testing.T){
  count:=0
  client:= &http.Client{Transport:youtubePreviewTransport(func(req *http.Request)(*http.Response,error){
   count++
   if req.Method!="GET"||req.URL.Scheme!="https"||req.URL.Host!=tc.host||req.URL.Path!=tc.path||req.URL.Query().Get("url")!=tc.canonical||req.Header.Get("Cookie")!=""||req.Header.Get("Authorization")!="" {t.Fatalf("unexpected request %s %s",req.Method,req.URL)}
   body:=`{"provider_name":"`+tc.provider+`","title":"Public preview","author_name":"Publisher","duration":12,"thumbnail_url":"https://evil.example/cover.png","html":"<iframe src='https://evil.example/media.mp3'></iframe>","download_url":"https://evil.example/media.mp3"}`
   return &http.Response{StatusCode:200,Header:http.Header{"Content-Type":{"application/json"}},Body:io.NopCloser(strings.NewReader(body)),Request:req},nil
  })}
  res,err:=NewResolver(Options{HTTPClient:client,DirectPlanSupported:true}).Resolve(context.Background(),tc.input)
  if err!=nil||count!=1||res.Source!=tc.source||res.Title!="Public preview"||res.Creator!="Publisher"||res.DurationSeconds!=12 {t.Fatalf("bad preview: %+v count=%d err=%v",res,count,err)}
  if len(res.Formats)!=0||len(res.Items)!=0||len(res.plans)!=0||res.Thumbnail!="" {t.Fatalf("preview admitted unsupported access: %+v",res)}
 })}
}
func TestProviderPublicPreviewRefusesNoncanonicalAndRedirects(t *testing.T) {
 for _,input:=range []string{"https://vimeo.com/123456/private-hash","https://soundcloud.com/user","https://vm.tiktok.com/short","https://www.tiktok.com/@creator/video/abc","https://www.tiktok.com:443/@creator/video/1234567890123456789"} {
  t.Run(input,func(t *testing.T){
   count:=0
   c:=&http.Client{Transport:youtubePreviewTransport(func(req *http.Request)(*http.Response,error){count++;t.Fatal("unexpected external request");return nil,nil})}
   res,err:=NewResolver(Options{HTTPClient:c}).Resolve(context.Background(),input)
   if err!=nil||count!=0||len(res.plans)!=0||res.Title!="" {t.Fatalf("unexpected noncanonical preview: %+v %v",res,err)}
  })
 }
 for _,status:=range []int{302,403,429,500} {t.Run(http.StatusText(status),func(t *testing.T){
  count:=0
  c:=&http.Client{Transport:youtubePreviewTransport(func(req *http.Request)(*http.Response,error){
   count++
   return &http.Response{StatusCode:status,Header:http.Header{"Content-Type":{"application/json"},"Location":{"https://evil.example"}},Body:io.NopCloser(strings.NewReader(`{"provider_name":"Vimeo","title":"Not a valid preview"}`)),Request:req},nil
  })}
  res,err:=NewResolver(Options{HTTPClient:c}).Resolve(context.Background(),"https://vimeo.com/123456")
  if err!=nil||count!=1||res.Title!=""||len(res.plans)!=0 {t.Fatalf("unexpected preview status: %+v %v",res,err)}
 })}
}
func TestTikTokMetadataOnlyWithExtractorEnabled(t *testing.T) {
 c:=&http.Client{Transport:youtubePreviewTransport(func(req *http.Request)(*http.Response,error){
  return &http.Response{StatusCode:200,Header:http.Header{"Content-Type":{"application/json"}},Body:io.NopCloser(strings.NewReader(`{"provider_name":"TikTok","embed_product_id":"1234567890123456789"}`)),Request:req},nil
 })}
 r:=NewResolver(Options{HTTPClient:c,ExtractorPath:"not-a-real-executable",EnableGeneric:true,DirectPlanSupported:true})
 r.run=func(context.Context,string,bool)([]byte,error){t.Fatal("TikTok metadata-only path invoked media extractor");return nil,nil}
 res,err:=r.Resolve(context.Background(),"https://www.tiktok.com/@creator/video/1234567890123456789")
 if err!=nil||res.Source!="tiktok"||res.Kind!=KindVideo||res.Status!=StatusMetadata||len(res.plans)!=0||res.Title!="" {t.Fatalf("unexpected preview result: %+v %v",res,err)}
}
