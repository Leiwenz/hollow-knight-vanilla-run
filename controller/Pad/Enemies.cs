using System;
using System.Collections.Generic;
using UnityEngine;

/// <summary>
/// Main-thread observer for visible sprites. No state writes, input, callbacks or hooks.
/// Positions and extents are world units from Renderer.bounds, not hidden hitboxes.
/// </summary>
public static class Enemies
{
    private const int Limit = 20;
    private const float Interval = 1f / 30f;
    private static readonly object[] Empty = new object[0];
    private static readonly List<Collider2D> Nearby = new List<Collider2D>(128);
    private static readonly HashSet<int> Seen = new HashSet<int>();
    private static readonly Plane[] Planes = new Plane[6];
    private static readonly List<Candidate> Visible = new List<Candidate>(24);
    private static Dictionary<int, Vector2> previous = new Dictionary<int, Vector2>();
    private static Dictionary<int, Vector2> current = new Dictionary<int, Vector2>();
    private static int lastCamera, lastScene;
    private static float lastScan = -1f, lastTime;
    private static object[] cache = Empty;

    private struct Candidate
    {
        public float distance;
        public int id;
        public object value;
    }

    public static object Scan(Vector2 hero)
    {
        Camera camera = Camera.main;
        if (!camera || !camera.isActiveAndEnabled || camera.pixelWidth <= 0 || camera.pixelHeight <= 0)
        {
            lastScan = -1f;
            return Empty;
        }
        int scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene().handle;
        int cameraId = camera.GetInstanceID();
        float now = Time.unscaledTime;
        if (scene != lastScene || cameraId != lastCamera || now < lastScan || lastScan < 0f)
        {
            previous.Clear();
            lastScene = scene;
            lastCamera = cameraId;
        }
        else if (now - lastScan < Interval)
        {
            return cache;
        }

        // The foreground plane in Hollow Knight is at z=0. Frustum tests below
        // reject nonvisible renderers even when a wide collider crosses the view.
        float depth = camera.WorldToViewportPoint(new Vector3(hero.x, hero.y, 0f)).z;
        if (depth <= 0f) return Empty;
        Vector2 lo = camera.ViewportToWorldPoint(new Vector3(0f, 0f, depth));
        Vector2 hi = camera.ViewportToWorldPoint(new Vector3(1f, 1f, depth));
        Vector2 size = new Vector2(Mathf.Abs(hi.x - lo.x), Mathf.Abs(hi.y - lo.y));
        GeometryUtility.CalculateFrustumPlanes(camera, Planes);
        float dt = Time.time - lastTime;
        Seen.Clear();
        Visible.Clear();
        current.Clear();
        Nearby.Clear();
        try
        {
            var filter = new ContactFilter2D { useTriggers = true };
            Physics2D.OverlapBox((lo + hi) * .5f, size, 0f, filter, Nearby);
            foreach (Collider2D shape in Nearby)
            {
                if (!shape || !shape.enabled) continue;
                Inspect(shape, camera.cullingMask, hero, dt);
            }
        }
        finally
        {
            Nearby.Clear();
        }
        Visible.Sort(Compare);
        int count = Math.Min(Limit, Visible.Count);
        object[] result = count == 0 ? Empty : new object[count];
        for (int i = 0; i < count; i++) result[i] = Visible[i].value;
        var old = previous;
        previous = current;
        current = old;
        lastTime = Time.time;
        lastScan = now;
        cache = result;
        return cache;
    }

    private static int Compare(Candidate a, Candidate b)
    {
        int cmp = a.distance.CompareTo(b.distance);
        return cmp != 0 ? cmp : a.id.CompareTo(b.id);
    }

    private static void Inspect(Collider2D shape, int mask, Vector2 hero, float dt)
    {
        var enemy = shape.GetComponentInParent<HealthManager>();
        var danger = shape.GetComponentInParent<DamageHero>();
        if ((!enemy || !enemy.isActiveAndEnabled) && (!danger || !danger.isActiveAndEnabled))
            return;
        bool hostile = enemy && enemy.isActiveAndEnabled;
        Component owner = hostile ? (Component)enemy : danger;
        var sprite = owner.GetComponent<Renderer>();
        if (!sprite) sprite = shape.GetComponentInParent<Renderer>();
        if (!sprite) sprite = owner.GetComponentInChildren<Renderer>();
        if (!sprite || !sprite.enabled || sprite.forceRenderingOff || !sprite.isVisible ||
            (mask & (1 << sprite.gameObject.layer)) == 0) return;
        Bounds box = sprite.bounds;
        if (box.size.x <= 0f || box.size.y <= 0f || !GeometryUtility.TestPlanesAABB(Planes, box))
            return;
        int id = sprite.GetInstanceID();
        if (!Seen.Add(id)) return;
        var tkSprite = sprite.GetComponent<tk2dBaseSprite>();
        if (tkSprite && tkSprite.color.a <= 0f) return;
        var nativeSprite = sprite as SpriteRenderer;
        if (nativeSprite && nativeSprite.color.a <= 0f) return;

        Vector2 center = box.center;
        Vector2 velocity = Vector2.zero;
        var body = shape.attachedRigidbody;
        if (body) velocity = body.linearVelocity;
        // For sprites translated directly rather than by physics, estimate motion
        // from successive visible origins. Ignore long gaps and teleports.
        Vector2 origin = sprite.transform.position;
        Vector2 before;
        if (velocity.sqrMagnitude < .0001f && dt > .001f && dt <= .15f &&
            previous.TryGetValue(id, out before))
        {
            Vector2 measured = (origin - before) / dt;
            if (measured.sqrMagnitude < 10000f) velocity = measured;
        }
        current[id] = origin;

        var animator = sprite.GetComponentInParent<tk2dSpriteAnimator>();
        var clip = animator && animator.isActiveAndEnabled ? animator.CurrentClip : null;
        string anim = clip == null ? "" : Short(clip.name);
        string name = Short(owner.name);
        string kind = hostile ? "enemy" : IsProjectile(name, velocity) ? "projectile" : "hazard";
        float dx = Mathf.Max(0f, Mathf.Abs(center.x - hero.x) - box.extents.x);
        float dy = Mathf.Max(0f, Mathf.Abs(center.y - hero.y) - box.extents.y);
        // Return only primitives. Unity vectors expose recursive properties to JSON.
        Visible.Add(new Candidate {
            id = id, distance = dx * dx + dy * dy,
            value = new {
                kind, name, anim,
                x = center.x, y = center.y, vx = velocity.x, vy = velocity.y,
                w = box.size.x, h = box.size.y,
                bounds = new { left = box.min.x, bottom = box.min.y, right = box.max.x, top = box.max.y }
            }
        });
    }

    private static string Short(string text)
    {
        if (String.IsNullOrEmpty(text)) return "";
        if (text.EndsWith("(Clone)", StringComparison.Ordinal))
            text = text.Substring(0, text.Length - 7).TrimEnd();
        return text.Length > 48 ? text.Substring(0, 48) : text;
    }

    private static readonly string[] ProjectileNames = {
        "projectile", "bullet", "shot", "spit", "fireball", "orb", "glob", "needle", "bomb", "dart"
    };

    private static bool IsProjectile(string name, Vector2 velocity)
    {
        if (velocity.sqrMagnitude > .25f) return true;
        foreach (string word in ProjectileNames)
            if (name.IndexOf(word, StringComparison.OrdinalIgnoreCase) >= 0) return true;
        return false;
    }
}
