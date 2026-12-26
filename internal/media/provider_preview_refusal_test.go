package media

import (
 "context"
 "io"
 "net/http"
 "strings"
 "testing"
)

// An extractor refusal or invalid response must not erase separately available
// official public preview metadata or manufacture a download permission.
func TestPublicProviderPreviewRetainsInspectionFailure(t *testing.T) {
 for _, provider := range []struct{link, name, host, path string}{
  {"https://soundcloud.com/creator/track", "SoundCloud", "soundcloud.com", "/oembed"},
  {"https://vimeo.com/123456", "Vimeo", "vimeo.com", "/api/oembed.json"},
 } {
  for _, outcome := range []struct{name, raw, expectedTitle, expectedCreator string; failure error}{
   {"access", "", "Public preview", "Public creator", errAccess},
   {"invalid", "{", "Public preview", "Public creator", nil},
   {"restricted with existing metadata", `{"availability":"private","title":"Existing title","uploader":"Existing creator","duration":12}`, "Existing title", "Existing creator", nil},
  } {
   t.Run(provider.name+"/"+outcome.name,func(t *testing.T){
    count:=0
    c:=&http.Client{Transport:youtubePreviewTransport(func(req *http.Request)(*http.Response,error){
     count++
     if req.URL.Scheme!="https" || req.URL.Host!=provider.host || req.URL.Path!=provider.path || req.Method!="GET" ||
      req.URL.Query().Get("url")!=provider.link || req.Header.Get("Authorization")!="" || req.Header.Get("Cookie")!="" {
      t.Fatalf("Unexpected official preview request: %s %s",req.Method,req.URL)
     }
     body:=`{"provider_name":"`+provider.name+`","title":"Public preview","author_name":"Public creator","duration":4,"download_url":"https://evil.example/never.mp3"}`
     return &http.Response{StatusCode:200,Header:http.Header{"Content-Type":{"application/json"}},Body:io.NopCloser(strings.NewReader(body)),Request:req},nil
    })}
    r:=NewResolver(Options{HTTPClient:c,ExtractorPath:"verified-helper",DirectPlanSupported:true})
    r.run=func(context.Context,string,bool)([]byte,error){return []byte(outcome.raw),outcome.failure}
    got,err:=r.Resolve(context.Background(),provider.link)
    if err!=nil || count!=1 || got.Title!=outcome.expectedTitle || got.Creator!=outcome.expectedCreator ||
     len(got.plans)!=0 || len(got.Formats)!=0 || len(got.Items)!=0 {t.Fatalf("missing preview or unexpected plan: requests=%d result=%+v error=%v",count,got,err)}
    switch outcome.name {
    case "access":
     want:=inspectionError(Classify(provider.link),errAccess)
     if got.Kind!=want.Kind||got.Status!=want.Status||got.Diagnostic!=want.Diagnostic||got.Message!=want.Message {t.Fatalf("Access diagnostic changed: %+v",got)}
    case "invalid":
     if got.Status!=StatusUnavailable||got.Diagnostic!="invalid" {t.Fatalf("Invalid diagnostic changed: %+v",got)}
    default:
     if got.Status!=StatusRestricted||got.Kind!=KindRestricted||got.DurationSeconds!=12 {t.Fatalf("Existing restricted metadata changed: %+v",got)}
    }
   })
  }
 }
}
