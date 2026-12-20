import test from "node:test";
import assert from "node:assert/strict";
import { createClient } from "@supabase/supabase-js";
import { config, owned, research } from "../app/research.ts";
const url = "https://example.supabase.co";
const key = "sb_publishable_test";
test("only public Supabase configuration is accepted", () => {
  assert.ok(config(url, key));
  for (const k of ["sb_secret_example", "", undefined, "service_role"])
    assert.equal(config(url, k), null);
  assert.equal(config("https://example.supabase.co.invalid", key), null);
});
test("foreign records are rejected, trial receipts are hidden", () => {
  const rows = ["trial-run-1", "trial-run-2", "run"].map((record_hash) => ({
    user_id: "a",
    record_hash,
  }));
  assert.deepEqual(owned(rows, "a"), [rows[2]]);
  assert.throws(() => owned([...rows, { user_id: "b" }], "a"));
  assert.throws(() => owned(rows, ""));
});
test("email OTP, verified user, scoped research and sign out using simulated responses", async () => {
  const user = {
    id: "owner",
    email: "trader@example.invalid",
    aud: "authenticated",
  };
  const calls = [];
  const db = createClient(url, key, {
    auth: {
      persistSession: false,
      autoRefreshToken: false,
      detectSessionInUrl: false,
    },
    global: {
      fetch: async (input, init) => {
        const u = new URL(input);
        calls.push(u.pathname);
        switch (u.pathname) {
          case "/auth/v1/otp":
            assert.equal(JSON.parse(init.body).email, user.email);
            return Response.json({});
          case "/auth/v1/verify":
            assert.equal(JSON.parse(init.body).type, "email");
            return Response.json({
              user,
              access_token: "test-session",
              refresh_token: "test-refresh",
              expires_in: 3600,
              token_type: "bearer",
            });
          case "/auth/v1/user":
            return Response.json(user);
          case "/rest/v1/research_records":
            assert.equal(
              new Headers(init.headers).get("authorization"),
              "Bearer test-session",
            );
            assert.equal(u.searchParams.get("user_id"), "eq.owner");
            assert.equal(
              u.searchParams.get("record_hash"),
              "not.in.(trial-run-1,trial-run-2)",
            );
            return Response.json([{ user_id: "owner", record_hash: "run" }]);
          case "/auth/v1/logout":
            return new Response(null, { status: 204 });
          default:
            throw Error("Unexpected request");
        }
      },
    },
  });
  assert.equal(
    (
      await db.auth.signInWithOtp({
        email: user.email,
        options: { shouldCreateUser: true },
      })
    ).error,
    null,
  );
  assert.equal(
    (
      await db.auth.verifyOtp({
        email: user.email,
        token: "000000",
        type: "email",
      })
    ).error,
    null,
  );
  const verified = await db.auth.getUser();
  assert.equal(verified.data.user.id, user.id);
  const runs = await research(db, user.id, new AbortController().signal);
  assert.equal(runs.length, 1);
  assert.equal((await db.auth.signOut({ scope: "local" })).error, null);
  assert.equal((await db.auth.getSession()).data.session, null);
  assert.equal(calls.length, 5);
});

test("reopen the exact older result while preserving user isolation", async () => {
  const hash = "a".repeat(64);
  const fetch = async (input) => {
    const params = new URL(input).searchParams;
    assert.equal(params.get("user_id"), "eq.owner");
    return Response.json([
      {
        user_id: "owner",
        record_hash:
          params.get("record_hash") === "eq." + hash ? hash : "recent",
      },
    ]);
  };
  const db = createClient(url, key, {
    auth: {
      persistSession: false,
      autoRefreshToken: false,
      detectSessionInUrl: false,
    },
    global: { fetch },
  });
  const data = await research(db, "owner", new AbortController().signal, hash);
  assert.deepEqual(
    data.map((x) => x.record_hash),
    [hash, "recent"],
  );
});
test("repair reports reject compound or out-of-scope edits and malformed evidence",()=>{
  const read=(patch,extra={})=>owned([{user_id:"a",record_hash:"x",repair:{
    version:2,conclusion:"review",trials:[],patch,...extra}}],"a")[0].repair;
  assert.equal(read({cooldown:1}).patch.cooldown,1);
  assert.equal(read({market:"NQ"}),undefined);
  assert.equal(read({cooldown:1,zones:"strict"}),undefined);
  assert.equal(read({text:"example"},{windows:[{}]}),undefined);
  assert.equal(read({text:"example"},{diagnosis:[{}]}),undefined);
});
test("v5 requires two prior single edits for a compound candidate",()=>{
 const single={label:"wait",reason:"screened"};
 const read=(parents,patch={cooldown:1,session:"London"},overrides={})=>owned([{user_id:"a",record_hash:"x",repair:{
  version:5,paired:true,selected_index:2,selected:"pair",conclusion:"review",holdout:{},stress:{},
  trials:[single,{...single,label:"session"},{label:"pair",reason:"eligible",parents}],patch,...overrides}}],"a")[0].repair;
 assert.equal(read([0,1]).patch.session,"London");
 for(const bad of [[0,0],[0,2],[0],[-1,1],null,undefined])assert.equal(read(bad),undefined);
 assert.equal(read([0,1],{cooldown:3,market:"NQ"}),undefined);
 assert.equal(read([0,1],{session:"Any"}),undefined);
 for(const opts of [{paired:false},{version:4},{exploratory:true},{stress:null},{selected_index:0}])
   assert.equal(read([0,1],undefined,opts),undefined);
});


test("V6 accepts eight trials and verifies paired edits",()=>{
  const trials=Array.from({length:8},(_,i)=>({label:String(i),reason:"checked",...(i>=5?{parents:[0,i-4]}:{})}));
  const read=(extra={})=>owned([{user_id:"a",record_hash:"x",repair:{
    version:6,paired:true,selected_index:7,selected:"7",conclusion:"review",holdout:{},stress:{},
    trials,patch:{text:"rules",cooldown:1},...extra}}],"a")[0].repair;
  assert.equal(read().trials.length,8);
  assert.equal(read({paired:false}),undefined);
  assert.equal(read({stress:null}),undefined);
  assert.equal(read({patch:{market:"NQ"}}),undefined);
});
