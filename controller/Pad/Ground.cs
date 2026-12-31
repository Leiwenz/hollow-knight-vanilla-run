using System;
using System.Collections.Generic;
using UnityEngine;
using GlobalEnums;

/// <summary>
/// One explicit main-thread request, e.g. from LateUpdate. No background work.
/// Only near, camera-clipped first contacts with a visible renderer are reported.
/// This is a rough ground profile, not a pathfinder or a safety guarantee.
/// </summary>
public static class Ground
{
    private const float Radius = 6f, Drop = 3.5f;
    private const float Left = .035f, Right = .965f, Bottom = .055f, Top = .87f;
    private const int HalfFan = 64;
    private const int Mask = (1 << (int)PhysLayers.TERRAIN) |
                             (1 << (int)PhysLayers.SOFT_TERRAIN) |
                             (1 << (int)PhysLayers.DAMAGE_ALL) |
                             (1 << (int)PhysLayers.ENEMY_ATTACK) |
                             (1 << (int)PhysLayers.ENEMIES) |
                             (1 << (int)PhysLayers.WATER);
    private static readonly object[] Empty = new object[0];

    private static bool Finite(float n) { return !float.IsNaN(n) && !float.IsInfinity(n); }
    private static double R(float n) { return Math.Round(n, 3); }

    private static object Unknown(string why)
    {
        return new { ok = false, uncertain = true, why = why, surfaces = Empty, walls = Empty, hazards = Empty };
    }

    public static object Scan(Vector2 hero)
    {
        if (!Finite(hero.x) || !Finite(hero.y)) return Unknown("anchor");
        try
        {
            GameManager gm = GameManager.UnsafeInstance;
            HeroController player = HeroController.UnsafeInstance;
            if (!gm || gm.gameState != GameState.PLAYING || gm.isPaused ||
                gm.IsInSceneTransition || gm.IsLoadingSceneTransition ||
                !player || !player.isActiveAndEnabled || player.cState == null ||
                player.cState.dead || player.cState.hazardDeath || player.cState.hazardRespawning ||
                player.cState.transitioning || player.cState.isPaused || Time.timeScale <= 0f)
                return Unknown("inactive");

            Vector3 pos = player.transform.position;
            if (!Finite(pos.x) || !Finite(pos.y) || !Finite(pos.z) ||
                Mathf.Abs(pos.x - hero.x) > .25f || Mathf.Abs(pos.y - hero.y) > .25f)
                return Unknown("anchor");
            Collider2D body = player.GetComponent<Collider2D>();
            if (!body || !body.enabled || body.isTrigger) return Unknown("body");
            Bounds bounds = body.bounds;
            if (!(bounds.size.x > .05f && bounds.size.x < 2f &&
                  bounds.size.y > .20f && bounds.size.y < 4f)) return Unknown("body");

            Camera cam = Camera.main;
            if (!cam || !cam.isActiveAndEnabled || cam.pixelWidth < 2 || cam.pixelHeight < 2 ||
                cam.transform.forward.z < .999f || cam.transform.up.y < .999f)
                return Unknown("camera");
            View v = new View(cam, pos, bounds);
            if (!v.Valid()) return Unknown("framing");
            return v.Trace(player.cState.onGround);
        }
        catch (Exception)
        {
            // A scene or camera may have gone away. Never publish a partial or stale result.
            return Unknown("unavailable");
        }
    }

    private enum Kind { Missing, Floor, Wall, Spike }

    // No scene, object or frame references survive the command.
    private sealed class View
    {
        private readonly Camera camera;
        private readonly Vector3 hero;
        private readonly Bounds body;
        private readonly Vector2 eye;
        private readonly float foot, xmin, xmax, ymin;
        private readonly ContactFilter2D filter;
        private readonly RaycastHit2D[] first = new RaycastHit2D[1];
        private readonly Collider2D[] occupied = new Collider2D[1];
        private readonly List<object> surfaces = new List<object>(8);
        private readonly List<object> walls = new List<object>(6);
        private readonly List<object> hazards = new List<object>(8);
        private Collider2D lastShape;
        private Renderer witness;
        private Kind lastKind;
        private Kind run;
        private float x0, x1, y0, y1, lastX;

        internal View(Camera cam, Vector3 pos, Bounds bounds)
        {
            camera = cam;
            hero = pos;
            body = bounds;
            foot = bounds.min.y;
            eye = new Vector2(bounds.center.x, bounds.max.y - bounds.size.y * .10f);
            float depth = cam.WorldToViewportPoint(pos).z;
            Vector3 lo = cam.ViewportToWorldPoint(new Vector3(Left, Bottom, depth));
            Vector3 hi = cam.ViewportToWorldPoint(new Vector3(Right, Top, depth));
            xmin = Mathf.Max(eye.x - Radius, lo.x);
            xmax = Mathf.Min(eye.x + Radius, hi.x);
            ymin = Mathf.Max(foot - Drop, lo.y);
            ContactFilter2D contacts = new ContactFilter2D();
            contacts.useTriggers = true;
            contacts.SetLayerMask(Mask);
            filter = contacts;
        }

        private bool Inside(float x, float y, float z)
        {
            Vector3 p = camera.WorldToViewportPoint(new Vector3(x, y, z));
            return p.x >= Left && p.x <= Right && p.y >= Bottom && p.y <= Top &&
                   p.z > camera.nearClipPlane && p.z < camera.farClipPlane;
        }

        internal bool Valid()
        {
            return xmin < eye.x && xmax > eye.x && ymin < foot &&
                   Inside(body.min.x, foot, hero.z) && Inside(body.max.x, body.max.y, hero.z) &&
                   Physics2D.OverlapPoint(eye, filter, occupied) == 0;
        }

        private static T OnShape<T>(Collider2D shape) where T : Component
        {
            T component = shape.GetComponent<T>();
            if (component) return component;
            Transform parent = shape.transform.parent;
            return parent ? parent.GetComponent<T>() : null;
        }

        private void Inspect(Collider2D shape)
        {
            lastShape = shape;
            lastKind = Kind.Missing;
            witness = OnShape<Renderer>(shape);
            if (!witness || !witness.enabled || witness.forceRenderingOff || !witness.isVisible ||
                (camera.cullingMask & (1 << witness.gameObject.layer)) == 0) return;
            SpriteRenderer sprite = witness as SpriteRenderer;
            if (sprite && (!sprite.sprite || sprite.color.a <= .05f)) return;

            DamageHero damage = OnShape<DamageHero>(shape);
            if (damage)
            {
                // DamageHero's numeric input to TakeDamage is not the HazardType enum.
                if (damage.isActiveAndEnabled && damage.hazardType == 2) lastKind = Kind.Spike;
                return;
            }
            int layer = shape.gameObject.layer;
            if (!shape.isTrigger && (layer == (int)PhysLayers.TERRAIN ||
                                     layer == (int)PhysLayers.SOFT_TERRAIN))
                lastKind = Kind.Floor;
        }

        private Kind Hit(Vector2 origin, float sx, float sy, out Vector2 point)
        {
            point = new Vector2();
            Vector2 dir = new Vector2(sx, sy).normalized;
            float distance = Radius + Drop + body.size.y;
            if (dir.x < 0f) distance = Mathf.Min(distance, (xmin - origin.x) / dir.x);
            if (dir.x > 0f) distance = Mathf.Min(distance, (xmax - origin.x) / dir.x);
            if (dir.y < 0f) distance = Mathf.Min(distance, (ymin - origin.y) / dir.y);
            if (!(distance > .001f) ||
                Physics2D.Raycast(origin, dir, filter, first, distance) < 1) return Kind.Missing;
            RaycastHit2D h = first[0];
            Collider2D shape = h.collider;
            if (!shape || !shape.enabled || h.distance <= .001f) return Kind.Missing;
            if (lastShape != shape) Inspect(shape);
            // No renderer, no answer. Never recast beyond this first obstruction.
            if (lastKind == Kind.Missing || !witness) return Kind.Missing;
            Bounds art = witness.bounds;
            Vector2 p = h.point;
            if (p.x < art.min.x - .02f || p.x > art.max.x + .02f ||
                p.y < art.min.y - .02f || p.y > art.max.y + .02f ||
                !Inside(p.x, p.y, art.center.z) || !Inside(p.x, p.y, hero.z)) return Kind.Missing;
            point = p;
            if (lastKind == Kind.Spike) return Kind.Spike;
            if (h.normal.y >= .96f) return Kind.Floor;
            if (Mathf.Abs(h.normal.x) >= .96f) return Kind.Wall;
            return Kind.Missing;
        }

        private void Flush()
        {
            Kind k = run;
            run = Kind.Missing;
            if (k == Kind.Missing) return;
            float y = (y0 + y1) * .5f;
            if (k == Kind.Spike)
            {
                if (hazards.Count < 12)
                    hazards.Add(new { kind = "spikes", x0 = R(x0), x1 = R(x1), y = R(y),
                                      dx0 = R(x0 - hero.x), dx1 = R(x1 - hero.x), dy = R(y - foot) });
                return;
            }

            // A single hit and narrow slivers do not demonstrate a place to stand.
            if (k != Kind.Floor || x1 - x0 < body.size.x + .08f || surfaces.Count >= 12) return;
            float mid = (x0 + x1) * .5f;
            float head = y1 + body.size.y + .04f;
            if (!Inside(mid - body.extents.x, head, hero.z) ||
                !Inside(mid + body.extents.x, head, hero.z)) return;
            Vector2 centre = new Vector2(mid, y1 + body.extents.y + .04f);
            Vector2 size = new Vector2(body.size.x + .04f, body.size.y);
            if (Physics2D.OverlapBox(centre, size, 0f, filter, occupied) != 0) return;
            surfaces.Add(new { kind = "level", x0 = R(x0), x1 = R(x1), y = R(y),
                               dx0 = R(x0 - hero.x), dx1 = R(x1 - hero.x),
                               dy = R(y - foot), mid = R(mid), dx = R(mid - hero.x) });
        }

        private void Sample(Kind k, Vector2 p)
        {
            if (k != Kind.Floor && k != Kind.Spike) { Flush(); return; }
            if (run != k || p.x < lastX - .02f || p.x - lastX > .49f ||
                p.y < y1 - .065f || p.y > y0 + .065f)
            {
                Flush();
                run = k;
                x0 = x1 = p.x;
                y0 = y1 = p.y;
            }
            x1 = Mathf.Max(x1, p.x);
            y0 = Mathf.Min(y0, p.y);
            y1 = Mathf.Max(y1, p.y);
            lastX = p.x;
        }

        private void Side(float height, int side)
        {
            Vector2 p;
            Vector2 origin = new Vector2(eye.x, foot + body.size.y * height);
            if (Physics2D.OverlapPoint(origin, filter, occupied) != 0) return;
            Kind k = Hit(origin, side, 0f, out p);
            if (k == Kind.Wall)
                walls.Add(new { kind = "face", x = R(p.x), y = R(p.y),
                                dx = R(p.x - hero.x), dy = R(p.y - foot) });
            if (k == Kind.Spike) { Sample(k, p); Flush(); }
        }

        internal object Trace(bool grounded)
        {
            // Monotone fan, horizontal edge to horizontal edge. No over-the-wall probes.
            for (int i = -HalfFan; i <= HalfFan; ++i)
            {
                float u = (float)i / HalfFan;
                Vector2 p;
                Kind k = Hit(eye, u, -.5f * (1f - Mathf.Abs(u)), out p);
                Sample(k, p);
            }
            Flush();
            for (int side = -1; side <= 1; side += 2)
            {
                Side(.15f, side);
                Side(.50f, side);
                Side(.85f, side);
            }
            bool any = surfaces.Count + walls.Count + hazards.Count > 0;
            return new { ok = any, uncertain = true, why = any ? "check_visible_frame" : "no_confirmed_contact",
                         footY = R(foot), grounded = grounded, surfaces = surfaces.ToArray(),
                         walls = walls.ToArray(), hazards = hazards.ToArray() };
        }
    }
}
