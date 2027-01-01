/* ============================================================
   Matloane and Lucas Construction (Pty) Ltd — three-scene.js
   Scroll-driven 3D building assembly (Three.js via CDN).
   Fallbacks: static image when CDN unavailable, reduced motion
   is respected, rendering pauses when off-screen, mobile-safe.
   ============================================================ */
(function () {
  "use strict";

  function init() {
    var wrap = document.getElementById("scene-wrap");
    if (!wrap) return;
    var progressBar = document.getElementById("scene-progress-bar");
    var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var isSmallScreen = window.innerWidth < 640;

    /* Fallback conditions */
    if (reduceMotion || typeof THREE === "undefined") {
      wrap.classList.add("fallback");
      if (progressBar) progressBar.style.width = "100%";
      return;
    }

    var canvas = document.getElementById("scene-canvas");
    var renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: !isSmallScreen, alpha: true });
    } catch (e) {
      wrap.classList.add("fallback");
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isSmallScreen ? 1.5 : 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;

    var scene = new THREE.Scene();
    var camera = new THREE.PerspectiveCamera(42, 1, 0.1, 200);
    camera.position.set(14, 9, 16);
    camera.lookAt(0, 3.2, 0);

    /* Lighting: warm sun + ambient + fill */
    var sun = new THREE.DirectionalLight(0xffe3b3, 1.35);
    sun.position.set(12, 18, 8);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.left = -16; sun.shadow.camera.right = 16;
    sun.shadow.camera.top = 16; sun.shadow.camera.bottom = -16;
    scene.add(sun);
    scene.add(new THREE.AmbientLight(0xbfd0e6, 0.55));
    var fill = new THREE.DirectionalLight(0x9db8dd, 0.35);
    fill.position.set(-10, 8, -10);
    scene.add(fill);

    /* Materials */
    var matConcrete = new THREE.MeshStandardMaterial({ color: 0xb9bdc4, roughness: 0.85, metalness: 0.05 });
    var matBrick = new THREE.MeshStandardMaterial({ color: 0xa85b3f, roughness: 0.9, metalness: 0.02 });
    var matGlass = new THREE.MeshStandardMaterial({ color: 0x7fb2d9, roughness: 0.15, metalness: 0.6, transparent: true, opacity: 0.85 });
    var matRoof = new THREE.MeshStandardMaterial({ color: 0x4a4f57, roughness: 0.7, metalness: 0.25 });
    var matSteel = new THREE.MeshStandardMaterial({ color: 0x8a8f98, roughness: 0.4, metalness: 0.7 });
    var matGround = new THREE.MeshStandardMaterial({ color: 0x2c333d, roughness: 1 });

    /* Ground */
    var ground = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), matGround);
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    scene.add(ground);

    /* Build stages: each part animates in (scale/position) by scroll progress */
    var parts = [];
    function addPart(mesh, from, to) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData.from = from;
      mesh.userData.to = to;
      mesh.userData.finalY = mesh.position.y;
      mesh.userData.finalScale = mesh.scale.clone();
      scene.add(mesh);
      parts.push(mesh);
      return mesh;
    }

    /* Stage 1 — Foundation slab */
    var foundation = new THREE.Mesh(new THREE.BoxGeometry(10, 0.5, 8), matConcrete);
    foundation.position.set(0, 0.25, 0);
    addPart(foundation, 0.0, 0.12);

    /* Stage 2 — Columns (steel/concrete) */
    var colGeo = new THREE.BoxGeometry(0.45, 3.4, 0.45);
    [[-4.2, -3.2], [4.2, -3.2], [-4.2, 3.2], [4.2, 3.2], [0, -3.2], [0, 3.2]].forEach(function (p, i) {
      var col = new THREE.Mesh(colGeo, matConcrete);
      col.position.set(p[0], 0.5 + 1.7, p[1]);
      addPart(col, 0.12 + i * 0.03, 0.30 + i * 0.03);
    });

    /* Stage 3 — First floor slab */
    var slab1 = new THREE.Mesh(new THREE.BoxGeometry(10, 0.4, 8), matConcrete);
    slab1.position.set(0, 3.9, 0);
    addPart(slab1, 0.34, 0.48);

    /* Stage 4 — Brick walls (front/back with window gaps via segments) */
    function wall(w, h, d, x, y, z) {
      var m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), matBrick);
      m.position.set(x, y, z);
      return m;
    }
    var wallParts = [
      wall(3.4, 3.2, 0.3, -3.1, 4.1 + 1.6, -3.85),
      wall(3.4, 3.2, 0.3, 3.1, 4.1 + 1.6, -3.85),
      wall(1.6, 1.1, 0.3, 0, 4.1 + 0.55, -3.85),
      wall(1.6, 0.9, 0.3, 0, 4.1 + 2.75, -3.85),
      wall(10, 3.2, 0.3, 0, 4.1 + 1.6, 3.85),
      wall(0.3, 3.2, 8, -4.85, 4.1 + 1.6, 0),
      wall(0.3, 3.2, 8, 4.85, 4.1 + 1.6, 0)
    ];
    wallParts.forEach(function (w, i) { addPart(w, 0.48 + i * 0.02, 0.62 + i * 0.02); });

    /* Stage 5 — Glass windows */
    var glass1 = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.65, 0.1), matGlass);
    glass1.position.set(0, 4.1 + 1.65, -3.85);
    addPart(glass1, 0.64, 0.72);
    var glass2 = new THREE.Mesh(new THREE.BoxGeometry(6, 1.6, 0.1), matGlass);
    glass2.position.set(0, 4.1 + 1.7, 3.85);
    addPart(glass2, 0.66, 0.74);

    /* Stage 6 — Second floor slab + roof */
    var slab2 = new THREE.Mesh(new THREE.BoxGeometry(10.4, 0.4, 8.4), matConcrete);
    slab2.position.set(0, 7.3, 0);
    addPart(slab2, 0.74, 0.84);

    var roof = new THREE.Mesh(new THREE.ConeGeometry(7.6, 2.2, 4), matRoof);
    roof.position.set(0, 8.6, 0);
    roof.rotation.y = Math.PI / 4;
    roof.scale.set(1, 1, 0.78);
    addPart(roof, 0.84, 0.96);

    /* Crane silhouette (simple, tasteful) */
    var crane = new THREE.Group();
    var mast = new THREE.Mesh(new THREE.BoxGeometry(0.35, 12, 0.35), matSteel);
    mast.position.y = 6;
    var jib = new THREE.Mesh(new THREE.BoxGeometry(9, 0.3, 0.3), matSteel);
    jib.position.set(2.5, 11.8, 0);
    var counter = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.8, 0.8), matSteel);
    counter.position.set(-2.4, 11.6, 0);
    var cable = new THREE.Mesh(new THREE.BoxGeometry(0.06, 5, 0.06), matSteel);
    cable.position.set(6.4, 9.2, 0);
    var hook = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.7, 0.7), matConcrete);
    hook.position.set(6.4, 6.5, 0);
    [mast, jib, counter, cable, hook].forEach(function (m) { m.castShadow = true; crane.add(m); });
    crane.position.set(-8.5, 0, -4);
    crane.userData.from = 0.9; crane.userData.to = 1.0;
    crane.userData.finalY = 0; crane.userData.finalScale = new THREE.Vector3(1, 1, 1);
    scene.add(crane);
    parts.push(crane);

    /* Progress -> part transforms */
    function applyProgress(p) {
      parts.forEach(function (mesh) {
        var from = mesh.userData.from, to = mesh.userData.to;
        var local = Math.max(0, Math.min(1, (p - from) / (to - from)));
        /* ease */
        local = local * local * (3 - 2 * local);
        var s = 0.001 + (mesh.userData.finalScale.x - 0.001) * local;
        mesh.scale.set(s, s, s);
        mesh.position.y = mesh.userData.finalY * local;
        mesh.visible = local > 0.001;
      });
      if (progressBar) progressBar.style.width = Math.round(p * 100) + "%";
    }

    /* Scroll progress within the scene section */
    var progress = 0;
    function computeProgress() {
      var rect = wrap.getBoundingClientRect();
      var vh = window.innerHeight;
      var total = rect.height + vh * 0.6;
      var done = vh * 0.85 - rect.top;
      progress = Math.max(0, Math.min(1, done / total));
    }

    /* Resize */
    function resize() {
      var w = wrap.clientWidth, h = wrap.clientHeight;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
    resize();
    window.addEventListener("resize", resize);

    /* Render loop with visibility + frame throttling */
    var running = true;
    var io = new IntersectionObserver(function (entries) {
      running = entries[0].isIntersecting;
    }, { threshold: 0.02 });
    io.observe(wrap);

    var last = 0;
    function loop(t) {
      requestAnimationFrame(loop);
      if (!running) return;
      if (t - last < 33) return; /* ~30fps cap */
      last = t;
      computeProgress();
      applyProgress(progress);
      /* Gentle camera drift */
      var drift = Math.sin(t * 0.00012) * 1.2;
      camera.position.x = 14 + drift;
      camera.position.y = 9 + Math.sin(t * 0.00009) * 0.5;
      camera.lookAt(0, 3.4, 0);
      renderer.render(scene, camera);
    }
    applyProgress(0);
    requestAnimationFrame(loop);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
