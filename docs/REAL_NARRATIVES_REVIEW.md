# Real narratives: the evidence

This is the evidence behind the numbers in STATE_OF_NTNRT.md, sections [5.12](STATE_OF_NTNRT.md#512-real-narratives), [5.13](STATE_OF_NTNRT.md#513-the-accusations-that-real-writers-make) and [5.14](STATE_OF_NTNRT.md#514-the-events-that-real-writers-tell). The [fourth sample](#accusing-passages-in-the-fourth-sample) belongs to 5.13 the [fifth](#events-in-the-fifth-sample) to 5.14, and the [sixth](#events-in-the-sixth-sample) and [seventh](#events-in-the-seventh-sample) to [5.15](STATE_OF_NTNRT.md#515-the-events-that-were-still-missing). The rest is about the third sample and lists each line of a report that was judged wrong or garbled, so that you can check the judging.

- **Sample:** 100 narratives (72 from the CFPB archive, 28 from NASA ASRS), drawn at random and scored once. SHA-256 of the sample file: `9ca5ea1733c69c15a888d9c57cf825ce208e0c80910ecd7b4d68c6869c6ece0d`.
- **Not listed:** the lines judged right: 161 of today's 188 events and 35 of its 46 changed sentences. "Before" is the code at `b8e8306`, "now" the code at `86b563e`.
- **Find a source:** `cfpb-` numbers are complaint IDs in the CFPB archive, `asrs-` numbers are ACNs in the ASRS report sets. `XXXX` was put there by the publisher.
- **Not in the repository:** the scripts that drew the sample and the full narratives.

## Observed events that are wrong

| Source | Report says | Why it is wrong | Before | Now |
|---|---|---|---|---|
| cfpb-2257158 | Reporter was removed from Reporter's account. | The $200 was removed, not Reporter. | yes | yes |
| cfpb-2071287 | The officers refused to come. | The merchant refused, not officers. | yes | yes |
| cfpb-2469890 | Reporter fell off. | The inquiries fell off. | yes |  |
| cfpb-2761871 | XXXX sent another email. | Reporter sent it. | yes |  |
| cfpb-1695392 | The owner of debt was paid. | The debt was paid, not its owner. | yes | yes |
| cfpb-1771691 | MCM complainted ID XXXX. | "Complaint ID" is a number, nobody complained. | yes |  |
| cfpb-2267965 | GA allowed Reporter's estranged husband access to Reporter's personal checking account without Reporter's authorization. | The bank did, "GA" is its state. | yes | yes |
| asrs-1884667 | Dispatch notified. | Dispatch was notified. | yes | yes |
| asrs-2023427 | Working Aircraft X performed re installation of vertical stabilizer tip. | Reporter did the work, on Aircraft X. |  | yes |
| asrs-2023427 | Working Aircraft X performed re installation of vertical stabilizer tip 4. | Reporter did the work. | yes |  |
| asrs-1945147 | The passenger contacted flight ops. | The Captain did. | yes |  |
| cfpb-2145721 | MY $5000.00 CD was making A LOT OF MONEY. | Reporter thought so; the bank says otherwise. |  | yes |
| cfpb-2145721 | MY{ $ 5000.00} CD was making A LOT OF MONEY. | Reporter thought so; the bank says otherwise. | yes |  |
| asrs-2033529 | Reporter shut down both engines. | Reporter told somebody else to do it. | yes | yes |

## Observed events that are garbled

| Source | Report says | Before | Now |
|---|---|---|---|
| cfpb-2071287 | Reporter's wife and Reporter applied qtr bath. | yes | yes |
| cfpb-1760335 | A XXXX, XXXX, XXXX and the escalation department with no assistance hung Reporter up on. | yes |  |
| cfpb-2334007 | Reporter ended up with both problems of having to fund Reporter's own and use loans as well as face unemployment with injuries. | yes | yes |
| cfpb-1302004 | Reporter started getting phone calls from something about Reporter's account. | yes | yes |
| cfpb-1407895 | Reporter received from the college. | yes |  |
| cfpb-2803541 | Reporter made a payment of{ $ 600.00 on XX/ XX/ XXXX. | yes |  |
| cfpb-2803541 | Reporter made a payment of{ $ 950.00 on XX/ XX/ XXXX and the payoff amount. | yes |  |
| cfpb-2803541 | Reporter purchased in XX/ XX/ XXXX. | yes |  |
| cfpb-2469890 | Reporter purchased Reporter's car XX/ XX/ XXXX and those inquiries. | yes |  |
| cfpb-2761871 | Reporter initiated a transaction in amount of{ $ 1500.00} USD on Coinbase.com Page 1. | yes |  |
| cfpb-2081814 | Reporter took out a private loan in order. | yes | yes |
| cfpb-2713082 | XX/XX/XXXX Non Sufficient Fund Fee Total Fees incurred total. | yes | yes |
| cfpb-1612209 | Reporter paid the XXXX up. | yes | yes |
| cfpb-1612209 | Reporter went down to member service show. | yes | yes |
| cfpb-2853406 | Reporter cancelled. | yes | yes |
| cfpb-1521017 | Reporter sent in an attempt. | yes |  |
| cfpb-1521017 | Reporter's attorney sent to Wells Fargo. | yes |  |
| cfpb-2241420 | Reporter lost. | yes | yes |
| cfpb-2145721 | Reporter put IN{ $ 5000.00. | yes |  |
| cfpb-1852026 | Reporter paid. | yes |  |
| cfpb-2267965 | Reporter was required. | yes | yes |
| cfpb-2814623 | Reporter started to learn. | yes | yes |
| asrs-2033529 | Reporter was sitting right seat FOs First Officer seat. | yes |  |
| asrs-2033529 | Reporter instructed the left seat operator Captain's seat. | yes |  |
| asrs-1884667 | Reporter was notified of a faint electrical cord aft cabin/galley area. |  | yes |
| asrs-1884667 | Reporter was notified of a faint electrical cord aft cabin/ galley area. | yes |  |
| asrs-2010947 | The technician notified maintenance control of this discrepancy in hopes. | yes | yes |
| asrs-2040479 | The ladder went up into the wheel. | yes | yes |
| asrs-2040479 | Person 1 were assigned. | yes | yes |
| asrs-1806099 | Reporter notified. | yes | yes |
| asrs-1683768 | Reporter checked on Reporter's way. | yes | yes |
| asrs-2020865 | Reporter pushed NOTOC the system. | yes | yes |
| asrs-2020865 | Person C was tasked. | yes | yes |

## Changed sentences that are wrong or garbled

| Verdict | Narrative | Report | Before | Now |
|---|---|---|---|---|
| wrong | XXXX XXXX falsely reported a late payment on ... | XXXX XXXX reported a late payment on ... | yes | yes |
| garbled | ... to make the CFPB aware of unethical, possibly illegal interest-charging practices being carried on by US ... | ... to make the CFPB aware of possibly allegedly illegal interest-charging practices described as unethical being carried on by US ... |  | yes |
| garbled | ... on my account when the payments cleared ... | ... on my account when the payments cleared.. | yes |  |
| garbled | ... insurance are and where both the same ... ... | ... insurance are and where both the same... | yes |  |
| garbled | ... phone this on such and such date ... '. | ... phone this on such and such date.. '. | yes |  |
| garbled | ... me and millions of others at risk ... this is further exacerbated by ... | ... me and millions of others at risk.. this is further exacerbated by ... | yes |  |
| garbled | ... are used by companies that I use ... | ... are used by companies that I use.. | yes |  |
| garbled | ... was not a A320 dirty socks event... on approach about 6,000 AGL ... | ... was not a A320 dirty socks event.. on approach about 6,000 AGL ... | yes |  |
| garbled | This is either a scam or they have violated my rights. | This is described as either a scam or they have allegedly violated my rights. | yes | yes |
| garbled | ... legally servicing my account and the insane part is that was after ... | ... legally servicing my account and the part is that was after ... | yes | yes |
| garbled | ... is the XXXX complaint regarding identify fraud put forward concerning Synchrony ... | ... is the XXXX complaint regarding identify alleged fraud put forward concerning Synchrony ... | yes |  |
| garbled | This is the XXXX complaint regarding identify fraud put forward concerning ... | This is the XXXX complaint regarding alleged identify fraud put forward concerning ... |  | yes |
| garbled | He again threatened my husband to show ... | He again made statements described as threatened my husband to show ... | yes |  |
| garbled | The last time they threatened to show up, they ... | The last time they made statements described as threatened to show up, they ... | yes |  |
| garbled | In line with the multiple unethical credit reporting complaints as identitied via the internet, since the beginning of this year I have been disputing an account from Fair Collection and Outsourcing ( FCO ) | In line with the multiple credit described as unethical reporting complaints as identitied via the internet, since the beginning of this year I have been disputing an account from Fair Collection and Outsourcing ( FCO ). | yes |  |
| garbled | In line with the multiple unethical credit reporting complaints as identitied via ... | In line with the multiple credit described as unethical reporting complaints as identitied via ... |  | yes |
| garbled | As well as receiving a threatening/harassing phone call from a gentleman ... | As well as receiving a /allegedly harassing described as threatening phone call from a gentleman ... | yes | yes |
| garbled | ... I am immediately notified of any fraudulent activities. | ... I am immediately notified of any allegedly fraudulent activities. |  | yes |
| garbled | ... I am immediately notified of any fraudulent activities. | ... I am immediately notified of any activities described as fraudulent. | yes |  |
| garbled | ... seen it was clearly compromised as the undocumented company tried to also take another ... | ... seen it was compromised as the undocumented company appeared to try to also take another ... | yes |  |
| garbled | ... report and upon their findings of fraud I forwarded the bureaus ... | ... report and upon their findings of alleged fraud I forwarded the bureaus ... | yes | yes |
| garbled | ... the accounts had been identified as fraud. | ... the accounts had been identified as alleged fraud. | yes | yes |
| garbled | ... walked by and she was very clearly texting. | ... walked by and she was very texting. | yes | yes |

"Falsely reported" is judged wrong because the narrative loses the accusation. The word is still listed under ORIGINAL WORDING.

## Accusing passages in the third sample

This is the state **before** the work on accusations. The section after it has the new sample.

These 65 passages were picked by reading the 100 narratives. Some are arguable: "victim of fraud" accuses nobody by name.

| Source | Passage | Result |
|---|---|---|
| cfpb-2071287 | hindered the police investigation | **stated as fact** |
| cfpb-2071287 | he took without permission | **stated as fact** |
| cfpb-1760335 | violated my rights | marked |
| cfpb-1760335 | either a scam | marked |
| cfpb-1879836 | complete LIE | **stated as fact** |
| cfpb-1302004 | criminal organization | marked |
| cfpb-2334007 | manipulated by the legal | marked |
| cfpb-2334007 | forced me to resign | **stated as fact** |
| cfpb-2016030 | being harassed by Synchrony | marked |
| cfpb-1642769 | this harrassment | **stated as fact** |
| cfpb-2280849 | unfair practice | marked |
| cfpb-2860239 | and lies | marked |
| cfpb-2860239 | bullied out of | **stated as fact** |
| cfpb-2098916 | They tricked me and | marked |
| cfpb-2098916 | They tricked me just | marked |
| cfpb-2165612 | multiple unethical | marked |
| cfpb-2165612 | threatening/harassing | marked |
| cfpb-2165612 | illegal reporting | marked |
| cfpb-2165612 | ( false documentation ) | **stated as fact** |
| cfpb-2165612 | This false reporting | **stated as fact** |
| cfpb-1695392 | in violation of the Fair | **stated as fact** |
| cfpb-2480595 | is a fraudulent program that | marked |
| cfpb-2480595 | to scam m e | listed |
| cfpb-1727548 | illegally trying | **stated as fact** |
| cfpb-2310095 | the violation to my | **stated as fact** |
| cfpb-2310095 | again is a violation | **stated as fact** |
| cfpb-2310095 | violating my rights | marked |
| cfpb-2310095 | blatant disregard | **stated as fact** |
| cfpb-2723737 | this false collection | **stated as fact** |
| cfpb-2723737 | this false charge | marked |
| cfpb-1521017 | perjured | marked |
| cfpb-1852026 | falsely reported | marked |
| cfpb-1852026 | tried to destroy | marked |
| cfpb-1852026 | and lied | marked |
| cfpb-1852026 | predators | marked |
| cfpb-1346035 | hiding their true | listed |
| cfpb-1346035 | attempt to get around | **stated as fact** |
| cfpb-1504481 | is harrasing me | **stated as fact** |
| cfpb-1504481 | stop harrasing me | **stated as fact** |
| cfpb-1771691 | misrepresented amount | **stated as fact** |
| cfpb-1771691 | This is in violation | **stated as fact** |
| cfpb-1771691 | which is in violation | **stated as fact** |
| cfpb-2790844 | lying to me | marked |
| cfpb-2814623 | behind my back | listed |
| cfpb-2054195 | of unethical, possibly | marked |
| cfpb-2054195 | other illegal practices | marked |
| cfpb-2054195 | is unethical, if not | **stated as fact** |
| cfpb-2047776 | appears forged | **stated as fact** |
| cfpb-2047776 | forging documents | **stated as fact** |
| cfpb-2047776 | harassing me when | **stated as fact** |
| cfpb-2634017 | continues to harass | **stated as fact** |
| cfpb-2634017 | This harassment needs | marked |
| cfpb-2634017 | constant harassment | **stated as fact** |
| cfpb-2634017 | overstepping its maximum | **stated as fact** |
| cfpb-2634017 | for Unfair Business | **stated as fact** |
| cfpb-2634017 | as an unlawful debt | **stated as fact** |
| cfpb-2634017 | harassing either my | marked |
| cfpb-2634017 | appear to violate the laws | **stated as fact** |
| cfpb-2634017 | as a hostile debt | **stated as fact** |
| cfpb-2123248 | unacceptable and unethical | marked |
| cfpb-1644984 | stop the harassment | marked |
| cfpb-1674885 | victim of fraud | **stated as fact** |
| cfpb-1674885 | repeated fraud | marked |
| cfpb-2748256 | the theft of my | **stated as fact** |
| cfpb-2561969 | This is an abuse | marked |

## Accusing passages in the fourth sample

120 bank complaints, drawn at random and unread until the code was committed. The 98 passages were written down
before NTNRT ran on the texts. SHA-256 of the sample: `96aec82343e204137edf688844d785d3190245f0192a3ac9a4bc5f83c30cc8bc`.

**Counted:** the narrator says that somebody else did something dishonest, unlawful, abusive or malicious, or is so.
One row for each accusing word or phrase. **Not counted:** plain errors, bad service, denials, questions,
other people's words, and "a victim of identity theft" with nobody accused.

- **Before** and **Scored** are the independent result: old code, and the new code as committed before anyone read the sample.
- **After** is the code once faults seen here were fixed too. It is not an independent result.
- "Own opinion": the narrator already says "I believe" or "it seems", so a missing mark matters less.

One row in the last column was set by hand: "allegedly committed years of fraud" is marked, but the scoring script looks only at the word after "allegedly".

| Source | Words | Before | Scored | After |
|---|---|---|---|---|
| cfpb-2234262 | It 's fraud. | marked | marked | marked |
| cfpb-2805717 | was a fraudulent purchase | marked | marked | marked |
| cfpb-2805717 | my identity being stolen | listed | listed | listed |
| cfpb-2805717 | seem illegitimate (own opinion) | listed | listed | listed |
| cfpb-2805717 | in violation of Federal | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2805717 | are both fraudulent. | marked | marked | marked |
| cfpb-2681250 | This is illegal and | marked | marked | marked |
| cfpb-2143196 | several harassing phone | marked | marked | marked |
| cfpb-2143196 | They harass my | marked | marked | marked |
| cfpb-2877130 | using illegal tactics | marked | marked | marked |
| cfpb-2104461 | becoming malicious | **stated as fact** | listed | listed |
| cfpb-1890758 | is purposely delaying (own opinion) | marked | marked | marked |
| cfpb-1890758 | department harrasses me | **stated as fact** | marked | marked |
| cfpb-2675703 | total violation of | **stated as fact** | marked | marked |
| cfpb-1795376 | the harassing calls | marked | marked | marked |
| cfpb-1795376 | borders on harassment | **stated as fact** | listed | listed |
| cfpb-2643426 | accounts without my authorization | **stated as fact** | listed | listed |
| cfpb-2643426 | the fraudulent inquiries | marked | marked | marked |
| cfpb-2643426 | a fraud account | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2444521 | a false social | **stated as fact** | **stated as fact** | listed |
| cfpb-1373001 | reporting misleading information | marked | marked | marked |
| cfpb-2817405 | as a fraud. | marked | marked | marked |
| cfpb-2483892 | designed to mislead customers | listed | listed | listed |
| cfpb-2483892 | Equifax SCAMMING AN | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2483892 | Thief Practices work | marked | marked | marked |
| cfpb-2483892 | I was scammed and | **stated as fact** | **stated as fact** | listed |
| cfpb-2483892 | the scamming Equifax | marked | marked | marked |
| cfpb-2483892 | IN a THIEF PRACTICES | marked | marked | marked |
| cfpb-2483892 | IN SCAMMING PRACTICES | listed | listed | listed |
| cfpb-2483892 | FAULSE ADVERTIZEMENT | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2483892 | to illegally make | **stated as fact** | listed | listed |
| cfpb-2483892 | the illegal charges | marked | marked | marked |
| cfpb-2184587 | TransUnion Violated the | marked | marked | marked |
| cfpb-2203328 | years of fraud against | **stated as fact** | **stated as fact** | marked |
| cfpb-2203328 | used forged fabricated | listed | listed | listed |
| cfpb-2203328 | evidence of fraud but | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2203328 | system is so corrrupt | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2203328 | the fraud that Ocwen | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2572635 | of ( 2 ) fraudulent Chapter | marked | marked | marked |
| cfpb-2572635 | records are fraudulent. | marked | marked | marked |
| cfpb-2572635 | this was fraud and | **stated as fact** | listed | listed |
| cfpb-2572635 | they know is fraudulent. | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2572635 | 100 % false. | **stated as fact** | **stated as fact** | listed |
| cfpb-1865100 | the harassing phone | marked | marked | marked |
| cfpb-2286600 | has violated several | marked | marked | marked |
| cfpb-2631307 | for harassing me | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2631307 | apologize for harassment | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2631307 | apology for harassment | **stated as fact** | listed | listed |
| cfpb-2493094 | in an attempt to harm my | **stated as fact** | **stated as fact** | listed |
| cfpb-2493094 | fo rced me to close | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2493094 | actions forced me to | **stated as fact** | listed | listed |
| cfpb-2493094 | issued predatory documentation | **stated as fact** | marked | marked |
| cfpb-2493094 | very malicious wa | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2754784 | My card was stolen | marked | marked | marked |
| cfpb-2754784 | name that stole the | marked | marked | marked |
| cfpb-2754784 | person that stole the | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2754784 | XXXX stole half | marked | marked | marked |
| cfpb-1558116 | to report false information to | **stated as fact** | marked | marked |
| cfpb-1558116 | reporting false information and | **stated as fact** | marked | marked |
| cfpb-1688053 | started harrassing me | **stated as fact** | marked | marked |
| cfpb-1688053 | of harrassing calls | **stated as fact** | listed | listed |
| cfpb-1900332 | trying to pose as | **stated as fact** | **stated as fact** | listed |
| cfpb-1900332 | was a scam, I (own opinion) | marked | marked | marked |
| cfpb-2714148 | sharing of unlawful and | marked | marked | marked |
| cfpb-2550504 | the corrupt XXXX | marked | marked | marked |
| cfpb-2176717 | for a fraudulent credit | marked | marked | marked |
| cfpb-2176717 | Used harassing and | listed | listed | listed |
| cfpb-2064594 | getting harassed stating | **stated as fact** | listed | listed |
| cfpb-2064594 | This is extortion for | marked | marked | marked |
| cfpb-2748640 | is a retaliatory measure (own opinion) | marked | marked | marked |
| cfpb-2748640 | of retaliatory measure against | marked | marked | marked |
| cfpb-1577486 | that was stolen when | marked | marked | marked |
| cfpb-1841853 | stop harrassing me | **stated as fact** | marked | marked |
| cfpb-1841853 | and unfair to | marked | marked | marked |
| cfpb-1841853 | claim is false. | **stated as fact** | **stated as fact** | listed |
| cfpb-2248764 | elsewhere without my permission | **stated as fact** | listed | listed |
| cfpb-2850001 | must be against disclosure and (own opinion) | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2144632 | XXXX bogus calls | marked | marked | marked |
| cfpb-2634987 | be harassed by | **stated as fact** | **stated as fact** | listed |
| cfpb-2634987 | have violated the | **stated as fact** | listed | listed |
| cfpb-2634987 | stop harassing me | **stated as fact** | marked | marked |
| cfpb-2158467 | they are harassing me | marked | marked | marked |
| cfpb-2158467 | which is a violation of | **stated as fact** | marked | marked |
| cfpb-2158467 | form of harassment (own opinion) | **stated as fact** | listed | listed |
| cfpb-2158467 | are loan sharks (own opinion) | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2467756 | it is a violation of | **stated as fact** | marked | marked |
| cfpb-2467756 | to report false information | **stated as fact** | marked | marked |
| cfpb-2877814 | and without my prior agreement | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2589028 | and unauthorized charges | **stated as fact** | **stated as fact** | **stated as fact** |
| cfpb-2589028 | credit card scam. | **stated as fact** | **stated as fact** | listed |
| cfpb-1519015 | to unscrupulous business | marked | marked | marked |
| cfpb-2117534 | negative retaliation on | **stated as fact** | **stated as fact** | listed |
| cfpb-1645377 | have falsely reported | marked | marked | marked |
| cfpb-1645377 | call and harass with | marked | marked | marked |
| cfpb-2815229 | someone stole my | marked | marked | marked |
| cfpb-1983649 | illegitimate, fraudulent (own opinion) | marked | marked | marked |
| cfpb-1983649 | , fraudulent attempt (own opinion) | marked | marked | marked |
| cfpb-1983649 | a fictitious debt (own opinion) | marked | marked | marked |

## Events in the fifth sample

60 narratives (45 bank complaints, 15 aviation reports), drawn at random and unread until the code was committed. The 245 acts
were written down before NTNRT ran on the texts. SHA-256 of the sample: `82e667e59e0446f97eadc5e8567bde12b2dd3400caa080d62f27ea0ca05626ee`.

**Counted:** acts and recorded changes that the narrator says took place. **Not counted:** speech, thoughts, states, denials,
accusations, and what somebody else said happened. Repeated acts are mostly listed once.

- **Before** is the code at `9a900c7`, **Scored** the code at `3764d5f`, committed before anyone read the sample.
- **After** is the code once faults seen here were fixed too. It is not an independent result.
- "Unclear person": the act is listed under EVENTS WITH AN UNCLEAR PERSON.

**Two corrections after the first count.** The scoring script first accepted a wrong line as proof that an act was found
("Reporter was damaged" for "the aircraft was damaged"), and three accusations had been judged as right. Both were corrected,
for old and new code alike. The first count was 97 and 110 listed acts; the corrected one is 91 and 104.

### Wrong lines

| Source | Report says | Why | Before | Scored | After |
|---|---|---|---|---|---|
| cfpb-2305591 | "They" sent "it" to CORELOGIC an associate company. | XXXX said so, not Reporter. |  | yes | yes |
| cfpb-2883912 | Reporter applied. | "**Nor** have I applied": a denial. | yes | yes |  |
| cfpb-1757453 | Reporter was harmed. | A judgment about the bank, not an act. | yes | yes |  |
| cfpb-1717175 | Reporter's Bank of America account was frauded of $9500.00. | An accusation. |  | yes |  |
| cfpb-1717175 | Reporter's Bank of America account was hacked. | An accusation. |  | yes |  |
| cfpb-2356645 | The .an attorney hung up on Reporter. | Somebody at Tidalwave Finance hung up, not the attorney. | yes | yes |  |
| cfpb-2299858 | Reporter gave the guard Reporter's debit card number and $50.00. | "Caught me off guard": there is no guard. | yes | yes |  |
| cfpb-2433242 | "They" opened the account. | The bank claims it re-opened the account. |  | yes |  |
| cfpb-2319189 | Reporter made numerous attempts with both M& Reporter. | "M & I" is a bank. | yes | yes |  |
| asrs-2023499 | Reporter was damaged. | The aircraft was damaged. | yes | yes |  |

### Garbled lines

| Source | Report says | Why | Before | Scored | After |
|---|---|---|---|---|---|
| cfpb-1454200 | Reporter received an escrow. | "An escrow refund". | yes | yes | yes |
| cfpb-1757453 | A customer all Reporter's non-electronic payments were made. | Two sentences mixed up. | yes |  |  |
| cfpb-1757453 | Beginning XXXX/XXXX/XXXX payments were sent. | "Beginning" is not part of it. |  | yes | yes |
| cfpb-1295624 | Reporter contacted Chase and the rep. | The rep did the next thing. | yes | yes | yes |
| cfpb-1800990 | Reporter made a cash withdraw several purchases. | "And several purchases". | yes | yes | yes |
| cfpb-1800990 | Reporter showed money in the account. | Reporter looked at the account. | yes | yes | yes |
| cfpb-2680459 | Reporter turned in. | What was turned in is missing. | yes | yes |  |
| cfpb-2716022 | Reporter was listed. | Listed as what? | yes |  |  |
| cfpb-2270559 | "They" charged Reporter. | "Twice" is missing. |  | yes | yes |
| asrs-2032484 | "They" reviewed the move of Aircraft Y the move of Aircraft X into the hangar out of the hangar. | Word order. |  | yes | yes |
| asrs-2032484 | The Lead Technician went to the marshal. | "To the marshal in position". | yes | yes | yes |
| asrs-2061955 | Fire extinguisher bottles handled. | They are being handled without caps. | yes | yes | yes |

### Every act

The acts are abbreviated.

| Source | Act | Before | Scored | After |
|---|---|---|---|---|
| cfpb-2180395 | I called back | listed | listed | listed |
| cfpb-2180395 | went online | **missing** | **missing** | listed |
| cfpb-2180395 | got a contact number | listed | listed | listed |
| cfpb-2180395 | TD called again | **missing** | **missing** | **missing** |
| cfpb-2725939 | My Bankruptcy was discharged | listed | listed | listed |
| cfpb-2725939 | I was on hold | **missing** | **missing** | **missing** |
| cfpb-2577303 | Wells Fargo pulled hits | listed | listed | listed |
| cfpb-2305591 | I did make overpayments / over-payments I had sent | **missing** | **missing** | **missing** |
| cfpb-2305591 | XXXX cashed the checks | **missing** | **missing** | **missing** |
| cfpb-2305591 | documentation I sent him | **missing** | **missing** | **missing** |
| cfpb-2305591 | I purchased the house | **missing** | **missing** | **missing** |
| cfpb-2305591 | I did a refinance | **missing** | **missing** | **missing** |
| cfpb-2491826 | I opened an account | listed | listed | listed |
| cfpb-2491826 | I went to this company | **missing** | **missing** | listed |
| cfpb-2491826 | closed the account | **missing** | **missing** | listed |
| cfpb-2491826 | account was removed from report | **missing** | **missing** | **missing** |
| cfpb-2491826 | account was added to section | **missing** | **missing** | **missing** |
| cfpb-2491826 | I submitted a dispute | **missing** | listed | listed |
| cfpb-2491826 | I called Transunion | **missing** | listed | listed |
| cfpb-2491826 | I called XXXX | **missing** | listed | listed |
| cfpb-2867423 | received a court statement | listed | listed | listed |
| cfpb-2867423 | received this letter | listed | listed | listed |
| cfpb-2867423 | called Citibank | listed | listed | listed |
| cfpb-2867423 | transferred my call | **missing** | **missing** | **missing** |
| cfpb-2867423 | They called me | **missing** | **missing** | **missing** |
| cfpb-2867423 | I was provided with number | listed | listed | listed |
| cfpb-1454200 | received an escrow refund | **missing** | **missing** | **missing** |
| cfpb-1454200 | refund was provided | **missing** | **missing** | **missing** |
| cfpb-1454200 | contacted Wells Fargo | listed | listed | listed |
| cfpb-1454200 | received a message | listed | listed | listed |
| cfpb-1454200 | left several messages | listed | listed | listed |
| cfpb-1454200 | receiving this notice | **missing** | **missing** | **missing** |
| cfpb-2726058 | disputed two accounts | **missing** | **missing** | listed |
| cfpb-2883912 | reached out to company | **missing** | **missing** | listed |
| cfpb-2642925 | paid off my loan | listed | listed | listed |
| cfpb-2642925 | overpaid | **missing** | **missing** | **missing** |
| cfpb-2642925 | contacted the company | listed | listed | listed |
| cfpb-2362345 | They applied the payment | **missing** | unclear person | unclear person |
| cfpb-1783128 | found a collection item | **missing** | **missing** | **missing** |
| cfpb-1783128 | i called them | **missing** | unclear person | unclear person |
| cfpb-1783128 | I contacted XXXX | listed | listed | listed |
| cfpb-1783128 | they filed bankruptcy | **missing** | unclear person | unclear person |
| cfpb-1757453 | payments were made by bill payment | listed | **missing** | **missing** |
| cfpb-1757453 | payment was made by personal check | **missing** | **missing** | **missing** |
| cfpb-1605703 | got a text message | listed | listed | listed |
| cfpb-1605703 | tried using my rushcard at the ATM | **missing** | listed | listed |
| cfpb-1605703 | called rushcard | listed | listed | listed |
| cfpb-2487332 | contacted XXXX and Equifax | **missing** | **missing** | listed |
| cfpb-2487332 | contacted each creditor | listed | listed | listed |
| cfpb-2487332 | they updated my info | **missing** | unclear person | unclear person |
| cfpb-2487332 | removed the inquiries | **missing** | unclear person | unclear person |
| cfpb-1717175 | Someone deposited checks | listed | listed | listed |
| cfpb-1717175 | withdrew the money | listed | listed | listed |
| cfpb-1717175 | account was closed | **missing** | **missing** | **missing** |
| cfpb-1717175 | I filed a claim | listed | listed | listed |
| cfpb-1717175 | they took my claim | **missing** | unclear person | unclear person |
| cfpb-1295624 | I was contacted | listed | listed | listed |
| cfpb-1295624 | I had scheduled a payment | listed | listed | listed |
| cfpb-1295624 | both payments were taken out | **missing** | listed | listed |
| cfpb-1295624 | I contacted Chase | listed | listed | listed |
| cfpb-1295624 | rep sent me through management | **missing** | **missing** | **missing** |
| cfpb-1295624 | I called today | **missing** | **missing** | **missing** |
| cfpb-1295624 | they took the second payment | **missing** | **missing** | **missing** |
| cfpb-2494987 | Received a statement | **missing** | **missing** | **missing** |
| cfpb-2494987 | I have disputed | **missing** | **missing** | **missing** |
| cfpb-2494987 | it has been removed | **missing** | **missing** | **missing** |
| cfpb-2494987 | debt has been paid in full | **missing** | listed | listed |
| cfpb-2356645 | called tidalwave finance | listed | listed | listed |
| cfpb-2356645 | tried to settle my account | **missing** | **missing** | **missing** |
| cfpb-2356645 | she hung up on me | **missing** | **missing** | **missing** |
| cfpb-2356645 | he hung up on me | **missing** | **missing** | **missing** |
| cfpb-2299858 | took out a payday loan | listed | listed | listed |
| cfpb-2299858 | paid it back | **missing** | unclear person | unclear person |
| cfpb-2299858 | cards I purchased | **missing** | listed | listed |
| cfpb-2299858 | XXXX called my home phone | **missing** | **missing** | **missing** |
| cfpb-2299858 | he transferred me | **missing** | unclear person | unclear person |
| cfpb-2299858 | gave him my debit card number | **missing** | **missing** | unclear person |
| cfpb-2299858 | went to my bank | **missing** | **missing** | **missing** |
| cfpb-2299858 | cancelled the card | **missing** | **missing** | **missing** |
| cfpb-1730444 | another rep called me | listed | listed | listed |
| cfpb-1730444 | new card was sent | **missing** | **missing** | **missing** |
| cfpb-1730444 | XXXX has given me credit | **missing** | **missing** | **missing** |
| cfpb-1730444 | She transferred me | **missing** | unclear person | unclear person |
| cfpb-2116684 | checked my annual credit report | listed | listed | listed |
| cfpb-2116684 | disputed it with agencies | **missing** | **missing** | **missing** |
| cfpb-2116684 | agency filed a small claims | **missing** | **missing** | **missing** |
| cfpb-2116684 | got a letter from them | **missing** | **missing** | **missing** |
| cfpb-2433242 | they charged me a fee | **missing** | unclear person | unclear person |
| cfpb-2433242 | they honored an auto payment | **missing** | unclear person | unclear person |
| cfpb-2811021 | ECMC has been taking payments | **missing** | **missing** | **missing** |
| cfpb-1800990 | I made a deposit | listed | listed | listed |
| cfpb-1800990 | made a cash withdraw | listed | listed | listed |
| cfpb-1800990 | checked my account | listed | listed | listed |
| cfpb-1800990 | deposit had cleared | **missing** | **missing** | **missing** |
| cfpb-1800990 | fee charged to my account | **missing** | **missing** | **missing** |
| cfpb-2680459 | Turned in my lease | **missing** | **missing** | **missing** |
| cfpb-2680459 | received a bill | listed | listed | listed |
| cfpb-2680459 | They drafted another payment | **missing** | unclear person | unclear person |
| cfpb-2680459 | applied it against the balance | **missing** | unclear person | unclear person |
| cfpb-2680459 | turned in both keys | **missing** | **missing** | listed |
| cfpb-2680459 | dealer reimbursed me | **missing** | **missing** | **missing** |
| cfpb-2680459 | I did buy a new car | **missing** | **missing** | **missing** |
| cfpb-2680459 | I financed the new car | **missing** | **missing** | **missing** |
| cfpb-1429825 | I called Bank of America | listed | listed | listed |
| cfpb-1429825 | I checked my credit report | listed | listed | listed |
| cfpb-1429825 | they closed the account | **missing** | **missing** | **missing** |
| cfpb-2546426 | Advantage sent a replacement card | listed | listed | listed |
| cfpb-2546426 | Citi began using the new account | listed | listed | listed |
| cfpb-2546426 | contacted the office of CEO | listed | listed | listed |
| cfpb-2546426 | I have sent spreadsheets | listed | listed | listed |
| cfpb-1888872 | I petitioned for appointment | **missing** | **missing** | **missing** |
| cfpb-1888872 | bank started a foreclosure | **missing** | listed | listed |
| cfpb-1888872 | Court sent out a Notice | listed | listed | listed |
| cfpb-1888872 | I obtained it from DOT | **missing** | unclear person | unclear person |
| cfpb-2848553 | made an additional complaint | **missing** | **missing** | **missing** |
| cfpb-1600499 | previously submitted a complaint | listed | listed | listed |
| cfpb-1600499 | paid the account in full | **missing** | **missing** | **missing** |
| cfpb-1600499 | received a statement | listed | listed | listed |
| cfpb-1600499 | I immediately called them | **missing** | unclear person | unclear person |
| cfpb-1600499 | They removed this fee | **missing** | unclear person | unclear person |
| cfpb-2882742 | contacted Experian | listed | listed | listed |
| cfpb-2882742 | contacted XXXX on two occasions | listed | listed | listed |
| cfpb-2882742 | received a copy of my report | listed | listed | listed |
| cfpb-2882742 | received 3 reports | listed | listed | listed |
| cfpb-2882742 | sent a letter of validation | **missing** | **missing** | **missing** |
| cfpb-2319189 | they refused | **missing** | **missing** | **missing** |
| cfpb-2319189 | made numerous attempts | **missing** | **missing** | **missing** |
| cfpb-2802990 | all I received was | **missing** | **missing** | **missing** |
| cfpb-2802990 | started billing me | **missing** | unclear person | unclear person |
| cfpb-2802990 | went online to check | **missing** | **missing** | listed |
| cfpb-2802990 | I called to ask | **missing** | **missing** | **missing** |
| cfpb-2802990 | I have paid three times | listed | listed | listed |
| cfpb-1673102 | address change was submitted | **missing** | **missing** | **missing** |
| cfpb-1673102 | companies refused to remove | **missing** | unclear person | unclear person |
| cfpb-1673102 | they removed it | **missing** | **missing** | **missing** |
| cfpb-2885691 | filed complaint with AG | **missing** | **missing** | **missing** |
| cfpb-2732733 | spoke with supervisors | listed | listed | listed |
| cfpb-2732733 | reached out to XXXX | listed | listed | listed |
| cfpb-2732733 | received written documentation | **missing** | **missing** | **missing** |
| cfpb-2732733 | went to the Federal Court | listed | listed | listed |
| cfpb-2732733 | was provided with a letter | listed | listed | listed |
| cfpb-1337364 | filled out applications | listed | listed | listed |
| cfpb-1337364 | They sent a denial letter | **missing** | unclear person | unclear person |
| cfpb-1337364 | they sent $600 to my ex wife | **missing** | unclear person | unclear person |
| cfpb-2716022 | reviewed the collections attempt | listed | listed | listed |
| cfpb-2716022 | called the business | listed | listed | listed |
| cfpb-2716022 | my ex-wife took my child | **missing** | **missing** | **missing** |
| cfpb-2716022 | paid the amount | listed | listed | listed |
| cfpb-2716022 | contacted XXXX | listed | listed | listed |
| cfpb-2716022 | paid the entire balance | listed | listed | listed |
| cfpb-2716022 | disputed the collections with XXXX | listed | listed | listed |
| cfpb-2716022 | XXXX removed the collections | listed | listed | listed |
| cfpb-2716022 | disputed with Equifax | listed | listed | listed |
| cfpb-2716022 | SSN was provided | **missing** | **missing** | **missing** |
| cfpb-2270559 | they charged me twice | **missing** | **missing** | **missing** |
| cfpb-2270559 | my mortgage was sold | **missing** | unclear person | unclear person |
| cfpb-2270559 | attempted to pay my mortgage online | **missing** | listed | listed |
| cfpb-2270559 | their system kicked me off | **missing** | **missing** | **missing** |
| cfpb-2270559 | I paid again | **missing** | **missing** | **missing** |
| cfpb-2143858 | I shorted Schwab stock | listed | listed | listed |
| cfpb-2143858 | bought a put option | listed | listed | listed |
| cfpb-2143858 | We wrote checks | **missing** | **missing** | **missing** |
| cfpb-2603842 | I mailed a letter | listed | listed | listed |
| cfpb-2603842 | They sent letters back | **missing** | unclear person | unclear person |
| cfpb-2603842 | I have sent this | **missing** | **missing** | **missing** |
| asrs-1672981 | passenger dropped her phone | listed | listed | listed |
| asrs-1672981 | Mechanics were called | listed | listed | listed |
| asrs-1672981 | Mechanic deferred item | **missing** | **missing** | **missing** |
| asrs-1672981 | plane left | **missing** | **missing** | **missing** |
| asrs-2017070 | nozzles were replaced | **missing** | **missing** | **missing** |
| asrs-1695676 | personnel brought to our attention | **missing** | **missing** | **missing** |
| asrs-1695676 | battery was smoking | **missing** | **missing** | **missing** |
| asrs-1695676 | we got to the hotel | **missing** | unclear person | unclear person |
| asrs-2026576 | performed removal of panels | **missing** | **missing** | **missing** |
| asrs-2026576 | gained access | **missing** | **missing** | **missing** |
| asrs-2026576 | attempted to remove particles | **missing** | **missing** | **missing** |
| asrs-2026576 | work partner used a Dremel | **missing** | listed | listed |
| asrs-2026576 | I used the Dremel tool | **missing** | listed | listed |
| asrs-2026576 | I stopped | **missing** | **missing** | **missing** |
| asrs-2026576 | went to the inspector | listed | listed | listed |
| asrs-2061958 | Aircraft arrived in ZZZ | listed | listed | listed |
| asrs-2061958 | crew consulted with Maintenance Control | **missing** | **missing** | listed |
| asrs-2032484 | Aircraft X was moved into hangar | listed | listed | listed |
| asrs-2032484 | Aircraft Y was moved out | **missing** | **missing** | **missing** |
| asrs-2032484 | crew held a huddle | listed | listed | listed |
| asrs-2032484 | they reviewed the move | **missing** | unclear person | unclear person |
| asrs-2032484 | crew took their positions | **missing** | **missing** | listed |
| asrs-2032484 | Lead Technician went to the marshal position | listed | listed | listed |
| asrs-2032484 | I joined the Lead Technician | listed | listed | listed |
| asrs-2032484 | marshalled in the tug driver | listed | listed | listed |
| asrs-2032484 | wing walkers moved in | **missing** | **missing** | **missing** |
| asrs-2032484 | I moved to the front | **missing** | **missing** | **missing** |
| asrs-2032484 | Technician slowed the movement | listed | listed | listed |
| asrs-2032484 | I turned | **missing** | **missing** | **missing** |
| asrs-2032484 | walked back | listed | listed | listed |
| asrs-2032484 | motioned the driver | listed | listed | listed |
| asrs-2032484 | crew gathered | **missing** | listed | listed |
| asrs-2061955 | I brought this up | **missing** | **missing** | **missing** |
| asrs-2039328 | fuel pump came out | **missing** | **missing** | **missing** |
| asrs-2039328 | we tried to reinstall | **missing** | **missing** | **missing** |
| asrs-2039328 | we got out of the way | **missing** | unclear person | unclear person |
| asrs-2039328 | we called our Leads | **missing** | unclear person | unclear person |
| asrs-2039328 | fire department was notified | **missing** | listed | listed |
| asrs-1983756 | dispatched local maintenance | listed | listed | listed |
| asrs-1983756 | made a log book entry | listed | listed | listed |
| asrs-1983756 | station conducted searches | **missing** | **missing** | **missing** |
| asrs-1983756 | security inspection was completed | **missing** | **missing** | **missing** |
| asrs-1983756 | they accepted the search | **missing** | unclear person | unclear person |
| asrs-1946665 | We leveled off | **missing** | unclear person | unclear person |
| asrs-1946665 | pilot called the cockpit | **missing** | **missing** | **missing** |
| asrs-1946665 | we contacted Dispatch | **missing** | unclear person | unclear person |
| asrs-1946665 | We contacted the flight attendants | **missing** | unclear person | unclear person |
| asrs-1946665 | We ran checklists | **missing** | unclear person | unclear person |
| asrs-1946665 | We landed | **missing** | unclear person | unclear person |
| asrs-1946665 | Medics checked over the passenger | listed | listed | listed |
| asrs-1681119 | opened the cockpit window | listed | listed | listed |
| asrs-1681119 | gate agent managed to open the door | **missing** | **missing** | **missing** |
| asrs-1629428 | passenger exited lavatory | **missing** | **missing** | **missing** |
| asrs-1629428 | We called the Captain | **missing** | unclear person | unclear person |
| asrs-1629428 | Police met the aircraft | listed | listed | listed |
| asrs-1629428 | questioned the passenger | listed | listed | listed |
| asrs-1629428 | officers came onto the plane | listed | listed | listed |
| asrs-1629428 | we deplaned the aircraft | **missing** | unclear person | unclear person |
| asrs-1629428 | he dropped the vape pen | **missing** | unclear person | unclear person |
| asrs-1629428 | picked it up | **missing** | unclear person | unclear person |
| asrs-1629428 | We notified the police | **missing** | unclear person | unclear person |
| asrs-1629428 | they detained him | **missing** | unclear person | unclear person |
| asrs-1629428 | police tested the vape pen | listed | listed | listed |
| asrs-2023499 | performing maintenance on aircraft | listed | listed | listed |
| asrs-2023499 | I was flying the aircraft | listed | listed | listed |
| asrs-2023499 | it was damaged | **missing** | **missing** | **missing** |
| asrs-2023499 | plane I built | **missing** | listed | listed |
| asrs-1877898 | Passenger was standing in aisle | **missing** | **missing** | **missing** |
| asrs-1877898 | grabbed fire containment bag | listed | listed | listed |
| asrs-1877898 | called Captain | **missing** | **missing** | **missing** |
| asrs-1877898 | Gave containment bag to passenger | **missing** | **missing** | **missing** |
| asrs-1877898 | I grabbed halon | listed | listed | listed |
| asrs-1877898 | passed it to pilot | **missing** | unclear person | unclear person |
| asrs-1877898 | FA had come forward with halon | listed | listed | listed |
| asrs-1877898 | turned lights to bright | listed | listed | listed |
| asrs-1877898 | I gathered water | listed | listed | listed |
| asrs-1877898 | Passed cans | **missing** | **missing** | **missing** |
| asrs-1877898 | We formed a human chain | **missing** | unclear person | unclear person |
| asrs-1877898 | Firefighters boarded | listed | listed | listed |
| asrs-1877898 | removed items | **missing** | **missing** | **missing** |

## Events in the sixth sample

60 narratives (45 bank complaints, 15 aviation reports), drawn at random and unread until the code was committed. 278 acts were written down before NTNRT ran on the texts.

- SHA-256 of the sample: `91baa69c66e15c9ecdd4b21176a9157e60bf99948b1c50eea0c053f7eabb1643`; of the list of acts: `e30e307c31d1ad755b96fb833fd0eca436477ee01e2c3644392ac152b0ba05b2`.
- **Before** is the code at `461964d`, **Scored** the code at `29bb76f`, committed before the sample was drawn.
- **After** is the code once faults seen here were fixed too. It is not an independent result, and lines that are new in it are not judged in the tables.
- What is counted is the same as in the fifth sample.
- **Corrected after the first count.** Four acts were counted as missing only because the report spells or words them differently ("recieved"), and six garbled lines had been overlooked. The first count was 122 listed acts before and 130 now; the corrected one is 126 and 134.

### Wrong lines (sixth sample)

| Source | Report says | Why | Before | Scored | After |
|---|---|---|---|---|---|
| cfpb-1408303 | Reporter's information was sent to the States Attorney Office. | Part of a threat: "I would be arrested after my information was sent". |  | yes | yes |
| cfpb-1827380 | "They" designed the system. | An accusation, not an act. | yes | yes | yes |
| cfpb-2469909 | Reporter's manager continued to call saying. | The caller continued to call, not the manager. | yes | yes | yes |

### Garbled lines (sixth sample)

| Source | Report says | Why | Before | Scored | After |
|---|---|---|---|---|---|
| cfpb-1390406 | XXXX XXXX XXXX account number XXXX Experian refused to remove "this". | Two names run together. |  | yes | yes |
| cfpb-2469680 | Reporter took "it". | "I took it upon myself". | yes | yes | yes |
| cfpb-2785625 | Reporter followed the instructions XXXX XXXX, XXXX, XXXX and etc. | The object is lost. | yes | yes | yes |
| cfpb-2785625 | Reporter sent the guy. | What was sent is missing. | yes | yes | yes |
| asrs-2078132 | "We" bleed 2. | "Bleed 2" is a part of the aircraft. | yes | yes | yes |
| asrs-2078132 | Reporter called. | "I called for the checklist". |  | yes |  |
| asrs-2084653 | "He" instructed Reporter. | Instructed to do what? | yes | yes |  |
| asrs-2084653 | The Captain initiated Reporter. | The rest is missing. | yes | yes | yes |
| asrs-2084653 | The Captain instructed Reporter. | Instructed to do what? | yes | yes |  |
| asrs-2058897 | "We" referenced. | What was referenced is missing. | yes | yes |  |
| asrs-2027154 | "We" were waiting for the last few containers the NOTOC and doing the last briefings. | Words are missing. | yes | yes | yes |
| asrs-2027154 | Reporter pulled the APU. | "The APU fire handle". | yes | yes | yes |
| cfpb-1806209 | Reporter went with various loan officers from both Ditech and the previous servicer. | "Went over this with". | yes | yes | yes |
| cfpb-1975677 | Reporter was charged for the past four months. | The amount is missing. | yes | yes | yes |
| cfpb-1540954 | The final loan document was prepared with an incorrect mailing address XXXX XXXX for servicing. | The verb "passed to" is missing. | yes | yes | yes |
| cfpb-2492342 | Reporter made all XXXX credit bureaus. | "Aware" is missing. | yes | yes | yes |
| asrs-2021299 | A mechanic instructed "us". | Instructed to do what? | yes | yes |  |
| asrs-2029352 | Reporter went the aircraft. | "Went to observe". | yes | yes | yes |
| asrs-2031624 | "We" landed ARFF. | Runs into the next clause. | yes | yes | yes |
| asrs-2031624 | The Captain called. | "Called for the checklist". |  | yes |  |
| asrs-2022715 | Reporter elected. | Elected to do what? | yes | yes |  |
| asrs-2078132 | "We" continued to run. | Continued to run the checklist. | yes | yes | yes |
| asrs-2078132 | "We" notified Approach souls on board. | A list without its commas. | yes | yes | yes |
| asrs-2058897 | Reporter helped. | Helped to do what? | yes | yes |  |
| asrs-2019880 | Reporter helped. | Helped to do what? | yes | yes |  |
| asrs-2057354 | "We" were set up. | "Got set up" means got ready. | yes | yes | yes |
| asrs-2057354 | Reporter was set up. | "Got set up" means got ready. | yes | yes | yes |

### Every act (sixth sample)

| Source | Act | Before | Scored | After |
|---|---|---|---|---|
| cfpb-2681689 | XXXX accepted my request | listed | listed | listed |
| cfpb-2681689 | I have submitted information | listed | listed | listed |
| cfpb-1827380 | Capitol One has been charging me a fee | **missing** | **missing** | **missing** |
| cfpb-1408303 | received a phone call | listed | listed | listed |
| cfpb-1408303 | I called | **missing** | listed | listed |
| cfpb-2469909 | received the first call | **missing** | **missing** | **missing** |
| cfpb-2469909 | faxed the cease and desist | listed | listed | listed |
| cfpb-2469909 | mailed it | listed | listed | listed |
| cfpb-2320166 | I inherited 1/3 of this IRA | listed | listed | listed |
| cfpb-2320166 | account was established | listed | listed | listed |
| cfpb-2320166 | I moved the IRA-BDA | listed | listed | listed |
| cfpb-2320166 | BB&T charged me a fee | listed | listed | listed |
| cfpb-2320166 | BB&T took out the RMD | listed | listed | listed |
| cfpb-2026006 | I returned a BMW | **missing** | **missing** | listed |
| cfpb-2026006 | They accepted the car | unclear person | unclear person | unclear person |
| cfpb-2026006 | we received an invoice | unclear person | unclear person | unclear person |
| cfpb-2026006 | I called | **missing** | listed | listed |
| cfpb-2026006 | I provided the documentations | listed | listed | listed |
| cfpb-2026006 | mileage was checked | **missing** | **missing** | listed |
| cfpb-2832831 | I consolidated my debt | **missing** | **missing** | listed |
| cfpb-2832831 | I spoke to them | unclear person | unclear person | unclear person |
| cfpb-2799267 | I paid to XXXX | listed | listed | listed |
| cfpb-2799267 | I received a cold call | listed | listed | listed |
| cfpb-1390406 | Experian refused to remove | **missing** | unclear person | unclear person |
| cfpb-1390406 | I disputed this | **missing** | unclear person | unclear person |
| cfpb-1924895 | I was contacted by AFNI | **missing** | **missing** | **missing** |
| cfpb-1924895 | I paid the settlement amount | listed | listed | listed |
| cfpb-1924895 | received a letter today | listed | listed | listed |
| cfpb-1919999 | TD auto repossessed my car | **missing** | **missing** | **missing** |
| cfpb-1919999 | tow truck came | **missing** | **missing** | **missing** |
| cfpb-1919999 | called the police | **missing** | **missing** | **missing** |
| cfpb-1919999 | called the finance company | **missing** | **missing** | **missing** |
| cfpb-1919999 | someone sent me a letter of apology | **missing** | **missing** | **missing** |
| cfpb-1919999 | tow driver brought my car back | **missing** | **missing** | **missing** |
| cfpb-2772835 | i deposited a $100 bill | listed | listed | listed |
| cfpb-2772835 | email receipt i received | listed | listed | listed |
| cfpb-1779461 | Chase allowed someone to go online | **missing** | **missing** | **missing** |
| cfpb-1779461 | $12000 was taken | **missing** | **missing** | listed |
| cfpb-1779461 | payments were sent through EPAY | **missing** | **missing** | **missing** |
| cfpb-1779461 | XXXX has put the money back | listed | listed | listed |
| cfpb-1401876 | signed up for CareCredit | listed | listed | listed |
| cfpb-1401876 | I provided private information | listed | listed | listed |
| cfpb-1401876 | the credit was approved | **missing** | **missing** | listed |
| cfpb-1401876 | I contacted them | unclear person | unclear person | unclear person |
| cfpb-1806209 | I have been contacted by phone | **missing** | **missing** | **missing** |
| cfpb-1806209 | I went over this with loan officers | listed | listed | listed |
| cfpb-2818209 | account was removed by Equifax | **missing** | **missing** | **missing** |
| cfpb-2818209 | account was deleted from XXXX | **missing** | **missing** | **missing** |
| cfpb-2818209 | inquiry has been deleted | **missing** | **missing** | **missing** |
| cfpb-1867948 | XXXX charged off my account | listed | listed | listed |
| cfpb-1867948 | sent it to collections | unclear person | unclear person | unclear person |
| cfpb-2005518 | I have disputed this account | listed | listed | listed |
| cfpb-2005518 | I contacted Ally financial | listed | listed | listed |
| cfpb-2005518 | I have attached the response | listed | listed | listed |
| cfpb-2493129 | Navient charged off a loan | unclear person | listed | listed |
| cfpb-2493129 | new company has received proof | listed | listed | listed |
| cfpb-1784939 | went to the gas station | **missing** | **missing** | listed |
| cfpb-1784939 | filled my tank | **missing** | **missing** | **missing** |
| cfpb-1784939 | I put $30 into the tank | listed | listed | listed |
| cfpb-1784939 | Looked into my account | **missing** | **missing** | **missing** |
| cfpb-1784939 | I was released from the hospital | listed | listed | listed |
| cfpb-1784939 | They had put fees on my account | unclear person | unclear person | unclear person |
| cfpb-1784939 | I called | **missing** | **missing** | **missing** |
| cfpb-1784939 | They have reported me to XXXX | unclear person | unclear person | unclear person |
| cfpb-1975677 | I have been charged $100 | listed | listed | listed |
| cfpb-1975677 | was sent a spreadsheet | listed | listed | listed |
| cfpb-2209017 | I tried to log in | listed | listed | listed |
| cfpb-2209017 | i called | **missing** | listed | listed |
| cfpb-2209017 | i received a letter | listed | listed | listed |
| cfpb-2196283 | I called Capital One | listed | listed | listed |
| cfpb-2196283 | was given a supervisor | listed | listed | listed |
| cfpb-2196283 | XXXX reduced my rate | listed | listed | listed |
| cfpb-2196283 | saved me half my interest | listed | listed | listed |
| cfpb-2726075 | case I opened | **missing** | **missing** | listed |
| cfpb-2726075 | I have attached copies | **missing** | **missing** | **missing** |
| cfpb-1540954 | payments were returned | listed | listed | listed |
| cfpb-1540954 | loan document was prepared | listed | listed | listed |
| cfpb-1540954 | passed to XXXX for servicing | **missing** | **missing** | **missing** |
| cfpb-1540954 | XXXX was emailed a copy | listed | listed | listed |
| cfpb-1540954 | borrower first contacted XXXX | **missing** | **missing** | **missing** |
| cfpb-1540954 | correspondence was mailed to wrong city | **missing** | listed | listed |
| cfpb-1540954 | statements were mailed to wrong city | listed | listed | listed |
| cfpb-2317484 | I applied for a card | listed | listed | listed |
| cfpb-2317484 | I was denied the card | **missing** | **missing** | **missing** |
| cfpb-2317484 | I recieved my card | listed | listed | listed |
| cfpb-2317484 | card they issued | **missing** | **missing** | **missing** |
| cfpb-2317484 | added fees | **missing** | **missing** | **missing** |
| cfpb-2317484 | I contacted them | unclear person | unclear person | unclear person |
| cfpb-2317484 | They refused | **missing** | **missing** | **missing** |
| cfpb-2492342 | Home Depot sold an account | listed | listed | listed |
| cfpb-2492342 | they have been contacting me | unclear person | unclear person | unclear person |
| cfpb-1307807 | I turned in my cable equipment | listed | listed | listed |
| cfpb-1307807 | credit score was pulled | **missing** | **missing** | listed |
| cfpb-2466780 | I tried to call the company | listed | listed | listed |
| cfpb-2466780 | received several calls | listed | listed | listed |
| cfpb-2466780 | one left a message | **missing** | **missing** | **missing** |
| cfpb-1964322 | I submitted my mortgage payment | listed | listed | listed |
| cfpb-1964322 | I wrote | **missing** | **missing** | listed |
| cfpb-1964322 | received a message back | **missing** | listed | listed |
| cfpb-2834722 | complaint filed with CFPB | **missing** | **missing** | **missing** |
| cfpb-2834722 | Capital One has been provided with proof | listed | listed | listed |
| cfpb-2834722 | (proof that) merchandise was returned | **missing** | listed | listed |
| cfpb-2492083 | Capital One filed a lawsuit | listed | listed | listed |
| cfpb-2492083 | I got an attorney | listed | listed | listed |
| cfpb-2492083 | they dropped the suit | unclear person | unclear person | unclear person |
| cfpb-2558925 | I checked all my reports | listed | listed | listed |
| cfpb-2558925 | I paid it immediately | unclear person | unclear person | unclear person |
| cfpb-2664258 | I have sent in 2 dispute letters | listed | listed | listed |
| cfpb-2664258 | response I received | **missing** | **missing** | unclear person |
| cfpb-2469680 | I called Convergent | **missing** | **missing** | **missing** |
| cfpb-2469680 | I started the process of purchasing | listed | listed | listed |
| cfpb-2469680 | I contacted the credit bureaus | **missing** | **missing** | **missing** |
| cfpb-2418016 | I received notice | listed | listed | listed |
| cfpb-2418016 | paid the debt in full | listed | listed | listed |
| cfpb-2418016 | I received a form | listed | listed | listed |
| cfpb-1963125 | I clicked on Open Account | **missing** | **missing** | **missing** |
| cfpb-2506099 | I moved to XXXX | listed | listed | listed |
| cfpb-2506099 | IFS began charging me | **missing** | **missing** | **missing** |
| cfpb-2506099 | I've made several inquiries | listed | listed | listed |
| cfpb-2506099 | I contacted the Office of Tax Revenue | listed | listed | listed |
| cfpb-2785625 | A guy offered his services | listed | listed | listed |
| cfpb-2785625 | I paid for the service | listed | listed | listed |
| cfpb-2785625 | followed his instructions | listed | listed | listed |
| cfpb-2785625 | I called my bank | listed | listed | listed |
| cfpb-2785625 | I called the companies | listed | listed | listed |
| cfpb-2785625 | the guy texts me | **missing** | **missing** | **missing** |
| cfpb-2785625 | information I sent him | listed | listed | listed |
| cfpb-2301085 | I called the company | listed | listed | listed |
| cfpb-2301085 | I went into my loan information online | listed | listed | listed |
| cfpb-2301085 | they had deferred my loan | **missing** | **missing** | **missing** |
| cfpb-2718606 | I made a payment | listed | listed | listed |
| cfpb-2718606 | he referred me back | unclear person | unclear person | unclear person |
| cfpb-2718606 | I received a letter | listed | listed | listed |
| cfpb-2718606 | Walmart had waived my payment | listed | listed | listed |
| cfpb-2718606 | Walmart sent me another letter | listed | listed | listed |
| cfpb-2718606 | I contacted them | unclear person | unclear person | unclear person |
| cfpb-2718606 | spoke with several agents | listed | listed | listed |
| cfpb-2718606 | I called my bank | listed | listed | listed |
| asrs-2021299 | received status message | **missing** | **missing** | **missing** |
| asrs-2021299 | (alerted) personnel alerted me | **missing** | listed | listed |
| asrs-2021299 | I opened the cockpit window | listed | listed | listed |
| asrs-2021299 | fireball exited the engine | **missing** | **missing** | **missing** |
| asrs-2021299 | FO requested Crash Fire and Rescue | **missing** | **missing** | **missing** |
| asrs-2021299 | who were dispatched | listed | listed | listed |
| asrs-2021299 | CS agent moved the jetbridge | listed | listed | listed |
| asrs-2021299 | opened door 2L | listed | listed | listed |
| asrs-2021299 | Passengers began to deplane | listed | listed | listed |
| asrs-2021299 | doors had been disarmed | listed | listed | listed |
| asrs-2021299 | rescue squad arrived | **missing** | **missing** | listed |
| asrs-2021299 | fire fighter made his way to the cockpit | **missing** | **missing** | listed |
| asrs-2078132 | we get an emergency call | **missing** | **missing** | **missing** |
| asrs-2078132 | we donned the oxygen masks | unclear person | unclear person | unclear person |
| asrs-2078132 | did memory items | **missing** | **missing** | **missing** |
| asrs-2078132 | We notified Approach | unclear person | unclear person | unclear person |
| asrs-2078132 | We pushed out the recirculation fan | unclear person | unclear person | unclear person |
| asrs-2078132 | We accomplished the checklists | unclear person | unclear person | unclear person |
| asrs-2078132 | We taxi off runway | **missing** | **missing** | **missing** |
| asrs-2078132 | We call the flight attendants | **missing** | **missing** | **missing** |
| asrs-2078132 | we notify Dispatch | **missing** | **missing** | **missing** |
| asrs-2078132 | I removed my mask | listed | listed | listed |
| asrs-2078132 | opened my vent | listed | listed | listed |
| asrs-2078132 | I make a PA | **missing** | **missing** | **missing** |
| asrs-2029352 | we got a fire warning | unclear person | unclear person | unclear person |
| asrs-2029352 | FO brought the aircraft to a stop | listed | listed | listed |
| asrs-2029352 | We completed the immediate action items | unclear person | unclear person | unclear person |
| asrs-2029352 | Fire Department responded | **missing** | **missing** | **missing** |
| asrs-2029352 | we restarted engine 3 | unclear person | unclear person | unclear person |
| asrs-2029352 | we switched PF/PM duties | unclear person | unclear person | unclear person |
| asrs-2029352 | I taxied the airplane | listed | listed | listed |
| asrs-2029352 | I spoke with the fire department | listed | listed | listed |
| asrs-2029352 | maintenance opened the cowl | **missing** | **missing** | listed |
| asrs-2029352 | I double checked with maintenance | listed | listed | listed |
| asrs-2084653 | we received a warning message | **missing** | **missing** | unclear person |
| asrs-2084653 | ATC gave us instructions | unclear person | unclear person | unclear person |
| asrs-2084653 | Captain got a call | listed | listed | listed |
| asrs-2084653 | I returned to the QRH | listed | listed | listed |
| asrs-2084653 | He transferred controls | unclear person | unclear person | unclear person |
| asrs-2084653 | he made more calls | **missing** | **missing** | **missing** |
| asrs-2084653 | coordinated with ATC | **missing** | **missing** | **missing** |
| asrs-2084653 | checklist triggered the evacuation | **missing** | **missing** | **missing** |
| asrs-2031624 | Captain reduced power | listed | listed | listed |
| asrs-2031624 | lowered the nose | listed | listed | listed |
| asrs-2031624 | we were receiving a call | unclear person | unclear person | unclear person |
| asrs-2031624 | I answered the call | **missing** | **missing** | **missing** |
| asrs-2031624 | I ran the QRH | listed | listed | listed |
| asrs-2031624 | Captain continued flying | listed | listed | listed |
| asrs-2031624 | we landed | unclear person | unclear person | unclear person |
| asrs-2031624 | ARFF inspected our aircraft | **missing** | **missing** | **missing** |
| asrs-2031624 | we parked | **missing** | **missing** | **missing** |
| asrs-2058897 | We were parked at a hard stand | unclear person | unclear person | unclear person |
| asrs-2058897 | Engine 2 was started | listed | listed | listed |
| asrs-2058897 | We pushed back | unclear person | unclear person | unclear person |
| asrs-2058897 | disconnected from ground crew | **missing** | **missing** | **missing** |
| asrs-2058897 | Engine 1 was started | listed | listed | listed |
| asrs-2058897 | inflight crew notified us | unclear person | unclear person | unclear person |
| asrs-2058897 | We referenced the airport company pages | unclear person | unclear person | unclear person |
| asrs-2058897 | performed the checklist | unclear person | unclear person | unclear person |
| asrs-2058897 | I referenced the odor guidance | listed | listed | listed |
| asrs-2058897 | I went to the back | listed | listed | listed |
| asrs-2058897 | customers were covering their faces | listed | listed | listed |
| asrs-2058897 | customers coughing (witnessed) | **missing** | **missing** | **missing** |
| asrs-2058897 | air stairs arrived | **missing** | **missing** | listed |
| asrs-2058897 | I helped deplane customers | listed | listed | listed |
| asrs-2058897 | opened the forward right door | **missing** | **missing** | listed |
| asrs-2023593 | I transferred flying duties | listed | listed | listed |
| asrs-2023593 | began running the checklist | listed | listed | listed |
| asrs-2023593 | Relief Pilot returned | listed | listed | listed |
| asrs-2023593 | we continued the checklist | unclear person | unclear person | unclear person |
| asrs-2023593 | I contacted Dispatch | listed | listed | listed |
| asrs-2023593 | FO performed a landing | listed | listed | listed |
| asrs-2023593 | Firefighting services followed us | **missing** | **missing** | unclear person |
| asrs-2023593 | came on board | **missing** | **missing** | listed |
| asrs-2023593 | passengers were deplaned | listed | listed | listed |
| asrs-2027741 | Master Warning System activated | listed | listed | listed |
| asrs-2027741 | Memory items were completed | listed | listed | listed |
| asrs-2027741 | APU fire switch was pressed | **missing** | **missing** | **missing** |
| asrs-2027741 | received the APU Fire checklist | listed | listed | listed |
| asrs-2027741 | We completed the checklist | unclear person | unclear person | unclear person |
| asrs-2038207 | I walked through the plane | listed | listed | listed |
| asrs-2038207 | (order) I ordered an evacuation | **missing** | **missing** | **missing** |
| asrs-2038207 | Donned masks | **missing** | **missing** | **missing** |
| asrs-2038207 | completed smoke evacuation | **missing** | **missing** | **missing** |
| asrs-2019880 | lead FA called | **missing** | **missing** | **missing** |
| asrs-2019880 | she vomited | **missing** | **missing** | **missing** |
| asrs-2019880 | I shut off PACK 2 | listed | listed | listed |
| asrs-2019880 | we initiated the Procedure | unclear person | unclear person | unclear person |
| asrs-2019880 | I shut down engines | **missing** | **missing** | **missing** |
| asrs-2019880 | We notified Maintenance Control | unclear person | unclear person | unclear person |
| asrs-2019880 | completed the safety form | unclear person | unclear person | unclear person |
| asrs-2019880 | notified the Chief Pilot | unclear person | unclear person | unclear person |
| asrs-2019880 | assisted the cabin crew | unclear person | unclear person | unclear person |
| asrs-2019880 | I worked with the Maintenance crew | **missing** | **missing** | **missing** |
| asrs-2019880 | I got back onboard | **missing** | **missing** | **missing** |
| asrs-2019880 | I helped them identify the smell | listed | listed | listed |
| asrs-2019880 | I left the aircraft | listed | listed | listed |
| asrs-2082029 | I called the Chief Pilot | listed | listed | listed |
| asrs-2082029 | Flight Attendants had come up | listed | listed | listed |
| asrs-2082029 | conference call was set up | **missing** | **missing** | **missing** |
| asrs-2025594 | I stepped out of the cockpit | listed | listed | listed |
| asrs-2025594 | I head back for my break | **missing** | **missing** | **missing** |
| asrs-2025594 | Set up the curtain | **missing** | **missing** | **missing** |
| asrs-2025594 | purser comes up to me | **missing** | **missing** | **missing** |
| asrs-2025594 | I call up to the front | **missing** | **missing** | **missing** |
| asrs-2025594 | Fire trucks followed us | unclear person | unclear person | unclear person |
| asrs-2025594 | Landed overweight | **missing** | **missing** | **missing** |
| asrs-2025594 | lights start flickering | **missing** | **missing** | **missing** |
| asrs-2022715 | back lighting went dark | **missing** | **missing** | **missing** |
| asrs-2022715 | O2 masks were donned | **missing** | **missing** | listed |
| asrs-2022715 | checklist was completed | **missing** | **missing** | **missing** |
| asrs-2022715 | I positioned my EVAS | listed | listed | listed |
| asrs-2022715 | Approach briefing was completed | **missing** | listed | listed |
| asrs-2022715 | vacated XXR | **missing** | **missing** | **missing** |
| asrs-2022715 | Cockpit windows were opened | listed | listed | listed |
| asrs-2022715 | we taxied to the area | unclear person | unclear person | unclear person |
| asrs-2022715 | Emergency slides were disarmed | **missing** | **missing** | listed |
| asrs-2022715 | left side door was opened | listed | listed | listed |
| asrs-2022715 | Crew stairs were brought | **missing** | **missing** | listed |
| asrs-2022715 | CFR entered | listed | listed | listed |
| asrs-2027154 | we were waiting for the containers | unclear person | unclear person | unclear person |
| asrs-2027154 | aircraft went down to battery power | listed | listed | listed |
| asrs-2027154 | I went back | listed | listed | listed |
| asrs-2027154 | looked out the L1 door | **missing** | **missing** | **missing** |
| asrs-2027154 | the tail was smoking | **missing** | **missing** | **missing** |
| asrs-2027154 | I ran back into the cockpit | listed | listed | listed |
| asrs-2027154 | I pulled the APU fire handle | listed | listed | listed |
| asrs-2027154 | We performed the checklist | unclear person | unclear person | unclear person |
| asrs-2027154 | discharged all 3 bottles | unclear person | unclear person | unclear person |
| asrs-2027154 | I called ZZZ ground | listed | listed | listed |
| asrs-2027154 | I turned off the emergency power | listed | listed | listed |
| asrs-2027154 | met in front of the nose | listed | listed | listed |
| asrs-2057354 | we raised the landing gear | unclear person | unclear person | unclear person |
| asrs-2057354 | The Flight Attendant called us | unclear person | unclear person | unclear person |
| asrs-2057354 | We contacted departure | unclear person | unclear person | unclear person |
| asrs-2057354 | FO flew the airplane | listed | listed | listed |
| asrs-2057354 | We landed | unclear person | unclear person | unclear person |
| asrs-2057354 | smoke stopped coming up | **missing** | **missing** | listed |
| asrs-2057354 | We returned to the Gate | unclear person | unclear person | unclear person |
| asrs-2057354 | deplaned the passengers | unclear person | unclear person | unclear person |

## Events in the seventh sample

40 narratives (30 bank complaints, 10 aviation reports), drawn at random and unread until the code was committed. 200 acts were written down before NTNRT ran on the texts.

- SHA-256 of the sample: `85d8e038bd62ee65a23b0e0290bd3c7838348647448a63d63d27f83141b0a69a`; of the list of acts: `1e71b32c912f65987149e30676ebca3f100c261afa243318e9c9caf9e019bd77`.
- **Before** is the code at `461964d`, **Scored** the code at `d1ca995`, committed before the sample was drawn.
- **After** is the code once faults seen here were fixed too. It is not an independent result, and lines that are new in it are not judged in the tables.
- What is counted is the same as in the fifth sample.
- **Corrected after the first count.** Six acts were matched wrongly: five counted as missing because the report words them differently ("utilized" for "used"), one counted as listed on the strength of another act. The first count was 69 listed and 47 unclear before, 75 and 50 now; the corrected one is 71 and 49, 78 and 52.

### Wrong lines (seventh sample)

| Source | Report says | Why | Before | Scored | After |
|---|---|---|---|---|---|
| cfpb-2056912 | Reporter billed. | Reporter was billed; did not bill. | yes | yes |  |
| cfpb-2056912 | "They" made an error. | A judgment, not an act. | yes | yes |  |
| cfpb-2799287 | (No person named) sent Reporter a letter. | The text names the bank. |  | yes |  |
| cfpb-2799287 | "They" dropped the ball. | A judgment ("dropped the ball"). | yes | yes |  |
| asrs-2081184 | The Tower team saved the day especially the watchful eye of Local Controller 2. | A judgment ("saved the day"). | yes | yes |  |
| asrs-2019514 | Aircraft Y rotated the local team. | Two clauses run together: the team observed, the aircraft rotated. | yes | yes |  |

### Garbled lines (seventh sample)

| Source | Report says | Why | Before | Scored | After |
|---|---|---|---|---|---|
| cfpb-2056912 | The ARA account recovery service concerning a XXXX Bank credit card contacted Reporter. | The actor carries a long description. |  | yes | yes |
| cfpb-1315061 | XXXX were closed. | "These accounts" is lost. |  | yes | yes |
| cfpb-2211908 | Reporter spoke a representative XXXX at XXXX. | The text itself lacks a word. | yes | yes | yes |
| cfpb-2211908 | Reporter faxed the request to the number effective XX/XX/XXXX. | "Effective" belongs to the cancellation. | yes | yes | yes |
| cfpb-2211908 | Reporter was given XXXX. | The number Reporter was given. | yes | yes | yes |
| cfpb-2478696 | "They" listed Reporter's payments. | "As delinquent" is missing. | yes | yes | yes |
| asrs-2032687 | Reporter directed the PM. | Directed to do what? | yes | yes | yes |
| asrs-2032687 | The aircraft accelerated to the point. | The rest is missing. | yes | yes | yes |
| asrs-2081184 | "Them" made an unprompted 180. | "Them" as the subject. | yes | yes | yes |
| asrs-1997702 | "We" reviewed the situation and QRH actions for loss of C HYD pressure in case. | Ends too early. | yes | yes | yes |
| asrs-1997702 | "We" applied the direction on page. | The page is missing. |  | yes | yes |
| asrs-2055150 | Reporter set the altitude in the Mode Control Panel and the First Officer. | The First Officer belongs to the next act. | yes | yes | yes |
| asrs-2055150 | The FO decreased. | Decreased what? | yes | yes | yes |
| asrs-1934551 | Reporter verified. | Verified what? | yes | yes | yes |
| asrs-2042812 | The aircraft on the short final proceeded to land with Reporter. | The aircraft landed while Reporter stood past the line. | yes | yes | yes |

### Every act (seventh sample)

| Source | Act | Before | Scored | After |
|---|---|---|---|---|
| cfpb-2869646 | I took out a loan | listed | listed | listed |
| cfpb-2869646 | I called today | **missing** | listed | listed |
| cfpb-2869646 | they have taken the information off their website | **missing** | **missing** | **missing** |
| cfpb-2869646 | they have blocked me from the information | unclear person | unclear person | unclear person |
| cfpb-2869646 | I went on their website | listed | listed | listed |
| cfpb-2056912 | I was contacted by ARA | **missing** | listed | listed |
| cfpb-2056912 | I paid them off | **missing** | **missing** | **missing** |
| cfpb-2056912 | I was just contacted this month | listed | listed | listed |
| cfpb-2056912 | billed for the same account | **missing** | **missing** | **missing** |
| cfpb-2056912 | I called them | unclear person | unclear person | unclear person |
| cfpb-2056912 | they called me back | unclear person | unclear person | unclear person |
| cfpb-2056912 | They refused to send it | unclear person | unclear person | unclear person |
| cfpb-2056912 | they composed a new letter | unclear person | unclear person | unclear person |
| cfpb-2799287 | commerce bank sent me a letter | **missing** | **missing** | **missing** |
| cfpb-2799287 | I paid in XXXX | listed | listed | listed |
| cfpb-2799287 | they disbursed XXXX | unclear person | unclear person | unclear person |
| cfpb-2296596 | I made a lump sum payment | listed | listed | listed |
| cfpb-2296596 | payment was only applied to one loan | listed | listed | listed |
| cfpb-2296596 | I was contacted | **missing** | **missing** | **missing** |
| cfpb-2296596 | representative reapplied my payment | **missing** | **missing** | **missing** |
| cfpb-2296596 | I tried to get them removed | **missing** | **missing** | **missing** |
| cfpb-1901997 | We were offered a FEMA loan | unclear person | unclear person | unclear person |
| cfpb-1901997 | we made monthly payments | **missing** | **missing** | **missing** |
| cfpb-1901997 | SBA/FEMA turned it over to a collection agency | unclear person | unclear person | unclear person |
| cfpb-1901997 | we disputed the debt | unclear person | unclear person | unclear person |
| cfpb-1901997 | verification came back | **missing** | **missing** | **missing** |
| cfpb-1901997 | They have refused to honor our requests | unclear person | unclear person | unclear person |
| cfpb-1315061 | credit report listed an item | **missing** | **missing** | **missing** |
| cfpb-1315061 | I contacted consumer finance | listed | listed | listed |
| cfpb-1315061 | I contacted Bank of America | listed | listed | listed |
| cfpb-1315061 | accounts were closed | **missing** | **missing** | **missing** |
| cfpb-2686790 | I applied for a credit card | listed | listed | listed |
| cfpb-2686790 | I submitted confirmation, copy, bill | listed | listed | listed |
| cfpb-2686790 | They refused to process the application | **missing** | **missing** | **missing** |
| cfpb-1464589 | I set up a Hardship Program | listed | listed | listed |
| cfpb-1464589 | I provided full documentation | listed | listed | listed |
| cfpb-1464589 | account was turned over to a collection agency | listed | listed | listed |
| cfpb-1464589 | agency began calling me | **missing** | **missing** | **missing** |
| cfpb-2309595 | I have since paid it off | unclear person | unclear person | unclear person |
| cfpb-2309595 | I sent numerous Certified Letters | listed | listed | listed |
| cfpb-2309595 | I submitted a complaint | listed | listed | listed |
| cfpb-2309595 | I missed payments | listed | listed | listed |
| cfpb-1680224 | They have called my house | unclear person | unclear person | unclear person |
| cfpb-2087089 | I left the cable service | listed | listed | listed |
| cfpb-2087089 | I gave them all their equipment | listed | listed | listed |
| cfpb-2087089 | I disputed the debt | listed | listed | listed |
| cfpb-2087089 | I called AFNI | **missing** | **missing** | **missing** |
| cfpb-2214005 | late payments were reported to bureaus | **missing** | **missing** | **missing** |
| cfpb-2214005 | I called to advise them | **missing** | listed | listed |
| cfpb-1506204 | I paid off a debt | listed | listed | listed |
| cfpb-1506204 | I have called them | **missing** | **missing** | **missing** |
| cfpb-2157356 | I have spoken with them numerous times | **missing** | **missing** | **missing** |
| cfpb-2157356 | I contacted them back | unclear person | unclear person | unclear person |
| cfpb-2157356 | i have been asked for payment | **missing** | **missing** | **missing** |
| cfpb-2503923 | I paid off my account | listed | listed | listed |
| cfpb-2503923 | The payment was sent through the Website | listed | listed | listed |
| cfpb-2503923 | the bank added a late charge | **missing** | **missing** | **missing** |
| cfpb-2503923 | I inquired about the late charge | listed | listed | listed |
| cfpb-2503923 | went through a string of supervisors | **missing** | **missing** | **missing** |
| cfpb-2503923 | it was refused | **missing** | **missing** | **missing** |
| cfpb-2818955 | I made 15 phone calls | listed | listed | listed |
| cfpb-2818955 | sent 3 emails | listed | listed | listed |
| cfpb-2818955 | used their live chat twice | listed | listed | listed |
| cfpb-2211908 | I sent the following letter | listed | listed | listed |
| cfpb-2211908 | I found the charges on my credit reports | **missing** | **missing** | **missing** |
| cfpb-2211908 | I spoke first a representative | listed | listed | listed |
| cfpb-2211908 | requested cancellation | **missing** | **missing** | **missing** |
| cfpb-2211908 | I spoke to XXXX | listed | listed | listed |
| cfpb-2211908 | I faxed the request | listed | listed | listed |
| cfpb-2211908 | I paid $99 on-line | listed | listed | listed |
| cfpb-2211908 | the collection notice was removed | listed | listed | listed |
| cfpb-2214026 | I have received a notice of sale | listed | listed | listed |
| cfpb-2214026 | my wife lost her job | listed | listed | listed |
| cfpb-2214026 | I began to default | listed | listed | listed |
| cfpb-2214026 | Our daughter moved in | unclear person | unclear person | unclear person |
| cfpb-2214026 | We have provided packages | unclear person | unclear person | unclear person |
| cfpb-2214026 | We have eliminated services | unclear person | unclear person | unclear person |
| cfpb-1413401 | I refinance(d) my house | **missing** | **missing** | **missing** |
| cfpb-1413401 | Countrywide put me into an FHA loan | **missing** | **missing** | **missing** |
| cfpb-2478696 | they put my payments into suspense | unclear person | unclear person | unclear person |
| cfpb-2478696 | they listed my payments as delinquent | unclear person | unclear person | unclear person |
| cfpb-2478696 | started the Foreclosure process | unclear person | unclear person | unclear person |
| cfpb-2478696 | They charged attorney fees | unclear person | unclear person | unclear person |
| cfpb-2478696 | They corrected the payments | **missing** | **missing** | **missing** |
| cfpb-2478696 | sending me a check | **missing** | **missing** | **missing** |
| cfpb-1928290 | I enrolled in a program | listed | listed | listed |
| cfpb-1928290 | my parents and I applied for loans | **missing** | **missing** | **missing** |
| cfpb-1928290 | received the student aid | unclear person | unclear person | unclear person |
| cfpb-1928290 | we took out Signature loans | **missing** | unclear person | unclear person |
| cfpb-1928290 | loans have been sold | **missing** | **missing** | **missing** |
| cfpb-1928290 | I have made late payments | listed | listed | listed |
| cfpb-2663293 | I utilized their website | listed | listed | listed |
| cfpb-2663293 | I have paid $50 to freeze my credit | listed | listed | listed |
| cfpb-2598010 | I submitted a dispute | listed | listed | listed |
| cfpb-2598010 | I found a name that was incorrect | **missing** | **missing** | **missing** |
| cfpb-2598010 | I found two addresses | **missing** | **missing** | **missing** |
| cfpb-2544496 | After contacting the company | **missing** | **missing** | **missing** |
| cfpb-2544496 | they sold the account to MCM | unclear person | unclear person | unclear person |
| cfpb-2878593 | I received a copy of my reports | listed | listed | listed |
| cfpb-1602937 | I received a trial plan offer | listed | listed | listed |
| cfpb-1602937 | I completed the 3 months | listed | listed | listed |
| cfpb-1602937 | I received an offer through the mail | **missing** | **missing** | **missing** |
| cfpb-1602937 | I spoke to my loan specialist | listed | listed | listed |
| cfpb-1602937 | I contacted Nationstar today | listed | listed | listed |
| cfpb-1602937 | I spoke to someone else | listed | listed | listed |
| cfpb-2550557 | Met with personal banker | **missing** | **missing** | **missing** |
| cfpb-2550557 | Went to the bank | **missing** | **missing** | unclear person |
| cfpb-2007479 | I was notified by Capital One | **missing** | **missing** | **missing** |
| cfpb-2007479 | I have called twice a week | **missing** | listed | listed |
| cfpb-2007479 | late payment has been posted | **missing** | **missing** | **missing** |
| cfpb-2007479 | They accepted one payment | unclear person | unclear person | unclear person |
| asrs-2032687 | Flight was vectored to base | **missing** | **missing** | **missing** |
| asrs-2032687 | I had to manually turn the aircraft | **missing** | **missing** | **missing** |
| asrs-2032687 | I directed the PM to go gear down | **missing** | **missing** | **missing** |
| asrs-2032687 | I elected to discontinue | **missing** | **missing** | **missing** |
| asrs-2032687 | the PM struggled to sequence the FMS | **missing** | **missing** | **missing** |
| asrs-2032687 | I opted to hit TO/GA | **missing** | **missing** | **missing** |
| asrs-2032687 | I overrode the auto throttle | listed | listed | listed |
| asrs-2032687 | we got an EGPWS warning | unclear person | unclear person | unclear person |
| asrs-2032687 | I climbed rapidly | listed | listed | listed |
| asrs-2032687 | We then stabilized | unclear person | unclear person | unclear person |
| asrs-2032687 | were vectored back around | unclear person | unclear person | unclear person |
| asrs-2081184 | I taxied Aircraft X | listed | listed | listed |
| asrs-2081184 | I continued their taxi | listed | listed | listed |
| asrs-2081184 | Aircraft X deviated | **missing** | **missing** | **missing** |
| asrs-2081184 | saw them make a 180 | unclear person | unclear person | unclear person |
| asrs-2081184 | I issued a left on taxiway 2 | listed | listed | listed |
| asrs-2081184 | Aircraft X had crossed the hold line | **missing** | **missing** | **missing** |
| asrs-1997702 | arrived after break | listed | listed | listed |
| asrs-1997702 | was briefed on the leak | listed | listed | listed |
| asrs-1997702 | We reviewed the situation | unclear person | unclear person | unclear person |
| asrs-1997702 | ran remaining items on the checklist | **missing** | unclear person | unclear person |
| asrs-1997702 | configured early | **missing** | **missing** | **missing** |
| asrs-1997702 | we got a TCAS TA | unclear person | unclear person | unclear person |
| asrs-1997702 | elected to follow the RA | **missing** | **missing** | **missing** |
| asrs-1997702 | accepted vectors back | unclear person | unclear person | unclear person |
| asrs-1997702 | We reset the MCP and FMC | **missing** | **missing** | **missing** |
| asrs-1997702 | We got clearance | unclear person | unclear person | unclear person |
| asrs-1997702 | We applied the direction on page x | **missing** | unclear person | unclear person |
| asrs-1997702 | we landed | unclear person | unclear person | unclear person |
| asrs-1997702 | We cleared the runway | unclear person | unclear person | unclear person |
| asrs-1997702 | we had fire crews examine the aircraft | **missing** | **missing** | **missing** |
| asrs-1997702 | received tug assistance | unclear person | unclear person | unclear person |
| asrs-1997702 | deplaned | **missing** | **missing** | **missing** |
| asrs-1997702 | Maintenance personnel met the aircraft | **missing** | listed | listed |
| asrs-2060625 | water was spilled on center console | **missing** | **missing** | **missing** |
| asrs-2060625 | We attempted to clean up the spill | **missing** | **missing** | **missing** |
| asrs-2060625 | both displays went blank | **missing** | **missing** | **missing** |
| asrs-2060625 | ZZZ Center set up a hold for us | listed | listed | listed |
| asrs-2060625 | ZZZ was able to contact the Company | **missing** | **missing** | **missing** |
| asrs-2060625 | we switched PM and PF duties | **missing** | **missing** | **missing** |
| asrs-2060625 | I landed the aircraft | listed | listed | listed |
| asrs-2060625 | We checked the Flight Manual | unclear person | unclear person | unclear person |
| asrs-2060625 | we reviewed the FOM diversion section | unclear person | unclear person | unclear person |
| asrs-2060625 | We ran through the briefing with the FAs | unclear person | unclear person | unclear person |
| asrs-2060625 | passengers were briefed | listed | listed | listed |
| asrs-2060625 | We used Guard | unclear person | unclear person | unclear person |
| asrs-2055150 | we leveled off at 10,000 ft | unclear person | unclear person | unclear person |
| asrs-2055150 | we heard a loud bang | **missing** | **missing** | **missing** |
| asrs-2055150 | ATC cleared us to a higher altitude | unclear person | unclear person | unclear person |
| asrs-2055150 | I set the altitude in the MCP | listed | listed | listed |
| asrs-2055150 | the FO pulled for open climb | **missing** | **missing** | **missing** |
| asrs-2055150 | received an ECAM warning | unclear person | unclear person | unclear person |
| asrs-2055150 | I set 10,000 ft back | listed | listed | listed |
| asrs-2055150 | the FO decreased power | listed | listed | listed |
| asrs-2055150 | the compressor stall ceased | **missing** | **missing** | **missing** |
| asrs-2055150 | handed the radios over to the FO | listed | listed | listed |
| asrs-2055150 | I ran the applicable checklist | listed | listed | listed |
| asrs-2055150 | completed the brief with the FAs | listed | listed | listed |
| asrs-2055150 | notified Dispatch | listed | listed | listed |
| asrs-2055150 | made a PA | listed | listed | listed |
| asrs-2055150 | briefed up the plan | **missing** | **missing** | **missing** |
| asrs-2055150 | returned to ZZZ | **missing** | **missing** | **missing** |
| asrs-1934551 | We were cleared direct ZZZZZ | unclear person | unclear person | unclear person |
| asrs-1934551 | I set 5700 ft in the ALT window | listed | listed | listed |
| asrs-1934551 | ATC called | **missing** | listed | listed |
| asrs-1934551 | we went below 13000 ft | unclear person | unclear person | unclear person |
| asrs-1934551 | We climbed back up | unclear person | unclear person | unclear person |
| asrs-1934551 | continued the approach | unclear person | unclear person | unclear person |
| asrs-1934551 | landed without incident | unclear person | unclear person | unclear person |
| asrs-2019514 | I was working Ground Control 1 and 3 | **missing** | **missing** | **missing** |
| asrs-2019514 | Aircraft X called me | listed | listed | listed |
| asrs-2019514 | take flight strips to the north controller | **missing** | **missing** | **missing** |
| asrs-2019514 | Local 1 was departing Aircraft Y | **missing** | **missing** | **missing** |
| asrs-2019514 | Aircraft Y rotated | **missing** | **missing** | **missing** |
| asrs-2019514 | data tag reappeared (observed) | **missing** | **missing** | **missing** |
| asrs-2030139 | I was holding short of Runway XXR | listed | listed | listed |
| asrs-2030139 | controller cleared us for takeoff | **missing** | **missing** | unclear person |
| asrs-2030139 | my student read back | **missing** | **missing** | **missing** |
| asrs-2030139 | We started moving across the bars | unclear person | unclear person | unclear person |
| asrs-2030139 | another aircraft called | **missing** | **missing** | **missing** |
| asrs-2030139 | I slammed on the brakes | listed | listed | listed |
| asrs-2030139 | the Cessna crossed directly in front | listed | listed | listed |
| asrs-2045362 | We taxied past the new line | unclear person | unclear person | unclear person |
| asrs-2042812 | I was cleared for takeoff | listed | listed | listed |
| asrs-2042812 | I added throttle | **missing** | **missing** | **missing** |
| asrs-2042812 | my takeoff clearance was cancelled | **missing** | listed | listed |
| asrs-2042812 | pulled power to idle | **missing** | **missing** | **missing** |
| asrs-2042812 | The aircraft proceeded to land | listed | listed | listed |
| asrs-2042812 | he exited the Runway | unclear person | unclear person | unclear person |
