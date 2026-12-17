# DarkVault Mod Moderation Security Specification

## 1. Data Invariants
1. A mod submission must have an authenticated, email-verified author (`authorUid == request.auth.uid`) and must start in `status == "pending"` with empty `reviewComment` and `reviewedByUid`.
2. Users cannot assign themselves admin privileges (`users/{userId}.role` must equal `"author"` on create and cannot be changed by non-admins).
3. Authors cannot self-approve or self-reject a submission, nor modify submissions whose status has reached terminal `"approved"` or `"rejected"`.
4. Only verified admins (`request.auth.token.email_verified == true` and bootstrapped admin email `maksimpoliebko100@gmail.com` or `/admins/{uid}`) may transition `status` to `"approved"`, `"rejected"`, or `"changes_requested"` and edit `reviewComment` / `reviewedByUid`.
5. Every string field, array (`hooks.size() <= 12`), and path ID (`^[a-zA-Z0-9_\-]+$`, `<= 128` chars) has strict boundary validation, and all `createdAt` / `updatedAt` timestamps must match `request.time`.
6. Unauthenticated and non-admin `list` queries can only access `status == "approved"` or verified-owner docs (`authorUid == request.auth.uid`), with zero `exists()`/`get()` calls inside `allow list`.

## 2. "Dirty Dozen" Attack Payloads (Expected: PERMISSION_DENIED)
1. **Unauthenticated Create**: Anonymous request writing to `/mod_submissions/sub_1` -> Denied by `isVerifiedUser()`.
2. **Self-Approved Create**: Signed-in author sets `status: "approved"` on create -> Denied by `incoming().status == 'pending'`.
3. **Spoofed Author UID**: Signed-in user `alice` creates doc with `authorUid: "bob"` -> Denied by `data.authorUid == request.auth.uid`.
4. **Shadow Field Injection**: Author includes extra field `isFeatured: true` -> Denied by `data.keys().hasOnly(...)`.
5. **Admin Role Escalation**: User creates `/users/alice` with `role: "admin"` -> Denied by `incoming().role == 'author'`.
6. **Privilege Escalation Update**: User updates `/users/alice` changing `role` -> Denied by `affectedKeys().hasOnly(['displayName', 'updatedAt'])`.
7. **Author Self-Approval Update**: Author updates `/mod_submissions/sub_1` setting `status: "approved"` -> Denied by author update branch requiring `incoming().status == 'pending'`.
8. **Terminal State Bypass**: Author edits mod after `status == "approved"` -> Denied by `existing().status in ['pending', 'changes_requested']`.
9. **Spoofed Timestamp**: Client sends backdated `createdAt` instead of `serverTimestamp()` -> Denied by `incoming().createdAt == request.time`.
10. **Path ID Poisoning**: Client writes `/mod_submissions/bad$$id` or >128 char ID -> Denied by `isValidId(submissionId)`.
11. **Oversized Code Bomb**: Client sends 1MB `code` string -> Denied by `data.code.size() <= 65000`.
12. **Blanket Queue Scraping**: Non-admin runs `getDocs(collection(db, "mod_submissions"))` without filtering `status == "approved"` or `authorUid == uid` -> Denied by `allow list` resource evaluation.
13. **Cross-Account Progress Tampering**: Signed-in user `bob` reads or writes `/users/alice/progress/main` or sets `uid: "alice"` -> Denied by `request.auth.uid == userId` and `data.uid == userId`.
14. **Arbitrary Progress Payload Bomb**: Client injects unknown keys or >200 achievements / negative stats into `PlayerProgress` -> Denied by `isValidPlayerProgress()` field/bounds checks.

