# iShareScreen passive marker, generated acceptance only
Retain this AGPL test fixture only in iShareScreen's copyleft lane. The original file is an exact preserved prefix of target.html. No real input, screenshots, captures, user records, app binary, runtime, or browser profiles are included.
MacBook Pro headless Chromium 149.0.7827.55; Playwright-core 1.61.1. Shell sandbox blocked MachPort bootstrap; successful bounded test used normal scoped command approval while retaining Chromium sandbox, offline context, no proxy, DNS disabled and a data URL. To reproduce against already-reviewed installed dependencies, set OWNED_PLAYWRIGHT to the absolute local playwright-core package and OWNED_CHROMIUM to the known headless executable, then run node probe.cjs target.html. Do not use a personal browser, network origin or live share.
Three generated gestures passed: stationary target 1, click target 5 then move to 9, drag target 12 to 9. Derived clicks [1,5]; Chromium issued a raw DOM click on the shared canvas for the drag. Heartbeats [3,27,49,69,92]. Marker strip SHA matched across heartbeat 49 to 69:
3d99a83e9f29c24c623cf621b264adeccc4e5f15ce0c70bde6bf124e132a8696
Initial digest f5123b0b77f75bb174fba00f05ae2999d2b87999c86a07c32f7a08f94237da4d.
Stationary digest c84a794e02f64ee52e2aad8cb3b13c7d441ebb6632633f995d26de06e0c0c813.
Drag digest 1caddd862ede3d380e3a5873445d744b71509151b0cb53d8241c84aeddfe1dfa.
Browser-generated Canvas2D paint/readback and text-hook results only. No native Mac input, live capture, viewer transport, cursor visibility or real display evidence. Digest values witnessed in one run, not invariants across new run IDs. Zero page errors.
