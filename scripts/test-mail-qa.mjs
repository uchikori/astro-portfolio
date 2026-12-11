import assert from "node:assert/strict";
import { test } from "node:test";
import { qaAllowed, documentedKeyFormat, HOST, RECIPIENT } from "../worker/mail-qa.mjs";
const now=Date.now();
const env={MAIL_QA_EXPIRES:new Date(now+3600000).toISOString(),CONTACT_HOSTNAME:HOST,
  CONTACT_FROM:"info@uchiwa-design.net",CONTACT_TO:"info@uchiwa-design.net",
  CONTACT_REPLY_TO:"info@uchiwa-design.net",CONTACT_TEST_EMAIL:RECIPIENT,CONTACT_DAILY_LIMIT:"10"};
const request=new Request("https://"+HOST+"/contact/");
test("exact dedicated hostname and fixed recipient policy",()=>{
  assert.equal(qaAllowed(request,env,now),true);
  for(const limit of ["1","2","11","50","100"]) assert.equal(qaAllowed(request,{...env,CONTACT_DAILY_LIMIT:limit},now),false);
  assert.equal(qaAllowed(new Request("https://www.uchiwa-design.net/"),env,now),false);
  for(const key of ["CONTACT_FROM","CONTACT_TO","CONTACT_REPLY_TO","CONTACT_TEST_EMAIL","CONTACT_HOSTNAME","CONTACT_DAILY_LIMIT"]){
    assert.equal(qaAllowed(request,{...env,[key]:"other"},now),false,key);
  }
});
test("expiry and invalid or excessive lifetime fail closed",()=>{
  for(const t of ["", "invalid", new Date(now-1).toISOString(),new Date(now+86400001).toISOString()]){
    assert.equal(qaAllowed(request,{...env,MAIL_QA_EXPIRES:t},now),false);
  }
});
test("only documented format boolean is returned, never the credential",()=>{
  const fake="api-"+"x".repeat(32);
  assert.equal(documentedKeyFormat(fake),1);
  for(const value of [undefined,"", "api-"+"x".repeat(12), fake+"\n", " "+fake, fake.slice(0,-1)+" ", "other-"+"x".repeat(32)]){
    assert.equal(documentedKeyFormat(value),0);
  }
});
