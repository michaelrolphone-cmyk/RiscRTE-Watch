# Shared Watch integration

This integration keeps the production Home entry point in `apps/clock/crown.c`.
The normal build uses the System and Utilities pins in `dependencies.lock.json`.
Its generated Home version stays at 0.27.0 and the source template at 0.21.0.
Provisioning and serial exit are selected through Runtime capabilities. The
compatibility CLI switches must continue to produce the same default ELF.

| Change | How the combined build uses it |
| --- | --- |
| #15, launcher metadata | Home retains its application ID, sets a display name and hides the duplicate launcher entry. Staging preserves the existing product-specific Clock shortcut. Alarms respect provider insets in both drawing and touch handling. |
| #16, Badge Home | The generic Home keeps Canvas, resident controls, tagged alarm ownership and the Runtime sleep path. Native time authority, Quick, tracing, default sleep settings and raster experiments remain explicit options. A terminal touch or Runtime failure stops further callbacks. |
| #23, shared Bringup | The shared entry and native diagnostics use the same safe-area layout information. The native loop uses Runtime monotonic time when available and falls back to the legacy health table. The shared module retains its four loader exports. |

## Reproducing a native Quick build

The original profile revisions remain in `profiles/`. The builder and native
alarm tests also accept one complete pair of recovered Badge source revisions.
Use System-Apps `40e7222b390023a79288ddc369ffa2f485f85486` and Utilities
`2e3fb04c17119a6371a3f286efbdf178ab9673eb` together. The builder records both
selected and original pins. Mixing the two pairs fails before compilation.

With the two repositories checked out as `System` and `Utilities` and the pinned
Xtensa compiler in `WATCH_APP_CC`, run the following from the Watch repository.

```sh
python3 -m unittest discover -s tests -t . -v
python3 scripts/test_quick_pending_barrier.py --system System --output dist/pending
python3 scripts/test_native_alarm.py --system System --utilities Utilities \
  --clock-edit-authority --native-quick-actions --output dist/native-alarm
python3 scripts/build.py --system System --utilities Utilities --role default \
  --time-authority native --native-alarm-v2 --clock-edit-authority \
  --native-quick-actions --output dist/native-quick
```

For shared diagnostics, follow `.github/workflows/shared-bringup.yml` with its
own System pin. Its checks include the native UI, shared controller, ASan and
UBSan, independent ELF rebuilds, and product store admission. Hardware wake,
battery, touch and radio behavior still require device testing.
