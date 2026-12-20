/* Invoked after the loading interstitial and provider promotion. No capture
 * or storage is added to panic handling, log callbacks, or timer-only wakes. */
#ifdef WATCH_CRASH_REPORT
#include "CrashReportSession.h"
#ifndef WATCH_CRASH_REPORT_NAMESPACE
#error Select a dedicated Home AppData namespace
#endif
static crash_report_session clock_crash;
static bool clock_crash_namespace_ready,clock_crash_namespace_warned;
static bool clock_crash_safe(void *context) {
 (void)context;uint32_t now;
 return clock_canvas_live() && !native_clock.halted && !clock_contexts_uncertain && !clock_broadcast_uncertain && alive(&now);
}
static bool clock_crash_prepare(void *context) {
 (void)context;
#ifdef WATCH_AUTOMATIC_PROVISION
 if(!clock_provision_close())return false;
#endif
 return clock_crash_safe(NULL) && clock_contexts_pause() && clock_broadcast_pause();
}
static void clock_crash_retain(void *context) {(void)context;watch_runtime_halt(&native_clock);}
static uint64_t clock_crash_now(void *context) {(void)context;uint32_t now=0;(void)alive(&now);return now;}
static void clock_crash_bind_namespace(uint64_t namespace_id) {
 clock_crash_modal=false;
 crash_report_session_hooks hooks={.runtime=rt,.safe=clock_crash_safe,.prepare_storage=clock_crash_prepare,
  .now=clock_crash_now,.retain=clock_crash_retain,.namespace_id=namespace_id};
 /* A unique provisioned file service is optional. The internal spool stays
  * authoritative when no service is available. This application never selects
  * a storage device or controls a storage transport. */
 hooks.files_enabled=true;hooks.files_instance=0;
 crash_session_init(&clock_crash,&hooks);
 clock_crash_namespace_ready=true;
}
static void clock_crash_init(void) {
 clock_crash_modal=false;clock_crash_namespace_ready=clock_crash_namespace_warned=false;
 uint64_t namespace_id=WATCH_CRASH_REPORT_NAMESPACE;
#ifdef WATCH_SHARED_HOME_BOOT
 if(!clock_shared_bindings_live())return;
#endif
 if(namespace_id)clock_crash_bind_namespace(namespace_id);
}
static bool clock_crash_step(void) {
 if(clock_handoff || clock_contexts_handoff || launcher_swipe_pending || clock_deferred_phase<4 || held || !clock_display_settled || clock_alarm_modal || picker.open || pqa_visible(&clock_quick.ui))return true;
 if(!clock_canvas_live()||native_clock.halted)return false;
 if(!clock_crash_namespace_ready){
  uint64_t namespace_id=WATCH_CRASH_REPORT_NAMESPACE;
#ifdef WATCH_SHARED_HOME_BOOT
  if(!clock_shared_bindings_live())return false;
#endif
  if(!namespace_id){
   if(!clock_crash_namespace_warned){rt->diagnostic("HOME crash namespace unavailable");clock_crash_namespace_warned=true;}
   return true; /* Never reinterpret zero as the invocation's unique storage. */
  }
  clock_crash_bind_namespace(namespace_id);
 }
 if(!crash_session_read(&clock_crash))return false;
 if(clock_crash.pending && !clock_crash.presented) {
  clock_crash_modal=true;
  if(!CLOCK_WAKE_MARK("crash-report-begin"))return false;
  if(!clock_crash_prepare(NULL))return false;
#ifdef WATCH_HOME_CANVAS
  if(clock_canvas_selected)home_canvas_touch_discard_navigation(&clock_canvas_touch);
#endif
  uint32_t offset=0,now=0,events=0;
  do {
   uint32_t next=offset;risc_display_surface_v1 s={0};
   if(!frame(&s) || !nova_watch_crash_report(&s,clock_crash.text,clock_crash.text_size,offset,&next) || !present())return false;
   if(!clock_key_read(&events,"WATCH_KEY stage=crash-discard"))return false;
   bool neutral=false,down=false;uint8_t id=0;
   for(;;) {
    if(!clock_crash_safe(NULL) || !alive(&now) || !clock_key_read(&events,"WATCH_KEY stage=crash-report"))return false;
    watch_launcher_observation o=launcher_touch_capture(&touch,now);
    if(!clock_canvas_live())return false;
#ifdef WATCH_HOME_CANVAS
    if(o.valid&&!o.count&&(o.navigation.pressed&(RISC_NAV_CONFIRM|RISC_NAV_BACK|RISC_NAV_HOME|RISC_NAV_RIGHT|RISC_NAV_DOWN|RISC_NAV_PAGE_FORWARD)))break;
#endif
    if(!o.valid || o.count>1){neutral=false;down=false;}
    else if(!o.count){if(neutral && down)break;neutral=true;}
    else if(neutral){if(down && id!=o.id){neutral=false;down=false;}else {down=true;id=o.id;}}
    if(events&1u)break;
    rt->yield_ms(20);
   }
   offset=next;
  }while(offset<clock_crash.text_size);
  clock_crash.presented=true;
  if(!crash_session_ack(&clock_crash))return false;
  watch_face_reset_contact(&picker);launcher_swipe_pending=launcher_activity_pending=false;
  (void)pqa_input(&clock_quick.ui,now,false,0,0,0,0,false);
  clock_crash_modal=false;
  if(!CLOCK_WAKE_MARK("crash-report-end"))return false;
 }
 return crash_session_checkpoint(&clock_crash);
}
#endif
