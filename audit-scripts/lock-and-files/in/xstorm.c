/* xstorm SEED SECONDS PROGRAMS: X11 programs like a Java one: windows, override-redirect menus of menus, clipboards; killed at random */
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <sys/wait.h>
static int R(int n){return rand()%n;}
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;}
static int quiet(Display*d,XErrorEvent*e){return 0;} static int gone(Display*d){_exit(0);}
static void program(unsigned seed,double secs){
  srand(seed); XSetErrorHandler(quiet); XSetIOErrorHandler(gone); alarm(40);
  Display*d=XOpenDisplay(NULL); if(!d)_exit(3); Window root=DefaultRootWindow(d),w[12];int n=0;double end=now()+secs;
  Atom clip=XInternAtom(d,"CLIPBOARD",0),utf=XInternAtom(d,"UTF8_STRING",0),targets=XInternAtom(d,"TARGETS",0),incr=XInternAtom(d,"INCR",0),
   type=XInternAtom(d,"_NET_WM_WINDOW_TYPE",0),popup=XInternAtom(d,"_NET_WM_WINDOW_TYPE_POPUP_MENU",0),st=XInternAtom(d,"_NET_WM_STATE",0),act=XInternAtom(d,"_NET_ACTIVE_WINDOW",0);
  if(R(8)==0){XSync(d,0);_exit(0);}
  while(now()<end){
    int k=R(16);
    if((k<3||!n)&&n<12){XSetWindowAttributes a={0};a.background_pixel=rand()&0xffffff;a.override_redirect=n&&R(2);a.event_mask=0x3ffff;
      w[n]=XCreateWindow(d,root,R(1200),R(700),1+R(500),1+R(400),0,CopyFromParent,InputOutput,CopyFromParent,CWBackPixel|CWOverrideRedirect|CWEventMask,&a);
      if(a.override_redirect){XChangeProperty(d,w[n],type,XA_ATOM,32,0,(unsigned char*)&popup,1);XSetTransientForHint(d,w[n],w[R(n)]);if(R(2))XGrabPointer(d,w[n],1,ButtonPressMask,1,1,None,None,CurrentTime);}
      XStoreName(d,w[n],"storm");XMapRaised(d,w[n]);n++;}
    else if(!n)continue;
    else{int i=R(n);Window x=w[i];switch(k){
      case 3:XUnmapWindow(d,x);break; case 4:XMapWindow(d,x);break;
      case 5:XDestroyWindow(d,x);w[i]=w[--n];break;
      case 6:XMoveResizeWindow(d,x,R(1300)-50,R(700),1+R(900),1+R(600));break;
      case 7:XSetSelectionOwner(d,R(2)?clip:XA_PRIMARY,x,CurrentTime);break;
      case 8:XConvertSelection(d,R(2)?clip:XA_PRIMARY,R(3)?utf:targets,utf,x,CurrentTime);break;
      case 9:XSetSelectionOwner(d,clip,None,CurrentTime);break;
      case 10:case 11:{XClientMessageEvent m={ClientMessage};m.window=x;m.format=32;m.message_type=R(2)?st:act;m.data.l[0]=R(3);m.data.l[1]=XInternAtom(d,R(2)?"_NET_WM_STATE_FULLSCREEN":"_NET_WM_STATE_MAXIMIZED_VERT",0);XSendEvent(d,root,0,SubstructureRedirectMask|SubstructureNotifyMask,(XEvent*)&m);break;}
      case 12:{XSetWindowAttributes a;a.override_redirect=R(2);XChangeWindowAttributes(d,x,CWOverrideRedirect,&a);break;}
      case 13:XSetInputFocus(d,x,RevertToParent,CurrentTime);break; case 14:XRaiseWindow(d,x);break; case 15:XClearArea(d,x,0,0,40,40,1);break;}}
    XFlush(d);
    while(XPending(d)){XEvent e;XNextEvent(d,&e);if(e.type==SelectionRequest&&R(5)){XSelectionRequestEvent*q=&e.xselectionrequest;XSelectionEvent s={SelectionNotify};s.requestor=q->requestor;s.selection=q->selection;s.target=q->target;s.time=q->time;s.property=q->property;
        if(q->target==targets){Atom t[2]={targets,utf};XChangeProperty(d,q->requestor,q->property,XA_ATOM,32,0,(unsigned char*)t,2);}
        else if(R(4)==0){long big=5000000;XChangeProperty(d,q->requestor,q->property,incr,32,0,(unsigned char*)&big,1);}
        else{char b[70000];memset(b,'a',sizeof b);XChangeProperty(d,q->requestor,q->property,utf,8,0,(unsigned char*)b,1+R(sizeof b));}
        XSendEvent(d,q->requestor,0,0,(XEvent*)&s);}}
    if(R(3))usleep(R(20000));
  }_exit(0);}
int main(int c,char**v){unsigned seed=atoi(v[1]);double end=now()+atof(v[2]);int m=atoi(v[3]),i,started=0;pid_t p[16]={0};srand(seed);
  while(now()<end){for(i=0;i<m;i++){if(!p[i]){int s=rand();started++;if(!(p[i]=fork()))program(s,0.2+s%5);}
      if(rand()%300==0)kill(p[i],9);
      if(waitpid(p[i],0,WNOHANG))p[i]=0;}usleep(20000);}
  for(i=0;i<m;i++)if(p[i])kill(p[i],9);printf("x programs %d\n",started);return 0;}
