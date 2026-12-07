# 后台测试数据

`backend-test-data.tar.gz` 是当前后台的测试快照，包含 SQLite 数据库、数据库引用的上传附件和 `manifest.json`（各表行数与文件 SHA-256）。项目、产品、业务记录、知识目录和账户授权均保留。

数据包移除了登录会话，并将全部账户密码替换为不可登录的随机值；不包含 `.env`、API 密钥、旧数据库备份或 WAL 文件。本机原始数据及密码不变。管理员启动时使用目标机器 `.env` 中配置的密码，其他测试账户可由管理员重置密码。

## 在新机器上恢复

先按项目 README 配置 `.env`，设置 `BOOTSTRAP_USER=admin` 和新的 `BOOTSTRAP_PASSWORD`。停止后台，确认 `data` 为空；已有数据时先将完整目录备份到其他位置，再创建空目录。然后在仓库根目录执行：

```sh
mkdir -p data
tar -xzf fixtures/backend-test-data.tar.gz -C data
docker compose up --build -d
```

使用新设置的管理员密码登录；管理员原有产品线、角色和项目授权保留。数据包是手动恢复用的测试数据，启动服务不会自动导入它。

## 更新数据包

为确保附件和数据库对应，先停止后台服务，再执行：

```sh
python3 scripts/package_test_data.py
```

脚本使用 SQLite backup API 生成快照，再从快照列出的路径复制附件，不修改源数据。可以用 `--data-dir` 和 `--output` 指定其他路径。更新后将数据包提交到 Git。
