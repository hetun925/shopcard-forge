# CONTRACTS_TODO

`src/contracts/`、CLI 接口签名与 `ARCHITECTURE.md` 在阶段 0 后由 `main` 独占维护。

规则：
1. 5 个并行分支**禁止**直接修改 `src/contracts/` 或 `ARCHITECTURE.md`。
2. 若现有契约不足以表达本模块需求，先在本分支内部用现有字段派生计算规避，**不要**绕过契约。
3. 把变更建议**追加到自己分支专属分区注释之内**（起止锚点注释本身保留不动、不修改其他分区、不在文件末尾公共区追加，以避免 5 分支合并冲突）。
4. 每条记录使用统一字段：`日期(UTC+8) | 提议人分支 | 目标文件/类型 | 建议新增或修改字段与类型 | 默认值 | 原因与兼容性影响`。不要写邮箱或个人绝对路径。

---

<!-- SECTION:feat/platform-rules -->
<!-- END SECTION:feat/platform-rules -->

<!-- SECTION:feat/card-renderer -->
<!-- END SECTION:feat/card-renderer -->

<!-- SECTION:feat/compliance-checker -->
<!-- END SECTION:feat/compliance-checker -->

<!-- SECTION:feat/offline-preview -->
<!-- END SECTION:feat/offline-preview -->

<!-- SECTION:feat/skill-docs -->
<!-- END SECTION:feat/skill-docs -->
