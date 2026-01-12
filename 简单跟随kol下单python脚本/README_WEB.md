# KOL跟单系统 - Web控制面板使用指南

## 🌐 Web界面功能

### 主要功能
1. **仪表盘** - 服务控制、系统状态、快速测试
2. **配置管理** - 可视化配置所有参数
3. **消息查看** - 实时查看AI处理的消息
4. **交易记录** - 查看交易历史
5. **实时日志** - SSE流式日志显示

## 🚀 启动方式

### 方式1: 使用启动脚本（推荐）
```bash
./start_web.sh
```

### 方式2: 手动启动
```bash
python3 web_server.py
```

然后访问: http://127.0.0.1:8080

## 📋 功能说明

### 1. 仪表盘
- **服务控制**: 启动/停止AI服务器和执行服务器
- **系统状态**: 实时显示服务运行状态
- **快速测试**: 发送测试消息验证系统

### 2. 配置管理
- **AI配置**: API Key、模型、代理等
- **KOL配置**: KOL名单、权重、白名单
- **交易配置**: 杠杆、仓位、止损等参数
- **交易所配置**: OKX和Bitget API配置

**注意**: 配置会保存在 `config/settings.json` 文件中

### 3. 消息查看
- 查看AI处理的消息记录
- 支持刷新获取最新消息

### 4. 交易记录
- 查看所有交易执行记录
- 包括开仓、平仓等操作

### 5. 实时日志
- 使用SSE技术实现实时日志流
- 自动滚动到最新日志
- 支持清空日志显示

## ⚙️ 配置说明

### 配置文件位置
`config/settings.json`

### 配置结构
```json
{
  "ai_config": {
    "api_key": "你的Gemini API Key",
    "base_url": "https://geminiapi.top/v1",
    "model_name": "gemini-3-pro-preview",
    "buffer_delay": 60,
    "proxy_url": "http://127.0.0.1:7897"
  },
  "kol_config": {
    "premium": ["neil", "sherlock"],
    "ordinary": ["unknown-trader", "soul"],
    "mediocre": ["sveezy", "江华"],
    "btc_whitelist": ["Ken", "soul", "sherlock", "neil"]
  },
  "trading_config": {
    "base_position_pct": 0.04,
    "max_lev_mainstream": 50,
    "max_lev_altcoin": 10
  },
  "exchange_config": {
    "okx": {
      "enabled": false,
      "apiKey": "",
      "secret": "",
      "password": ""
    }
  }
}
```

## 🔧 与原脚本的整合

目前Web界面提供了配置管理功能，但原脚本（Discord_PY.py 和 execution_server.py）仍然使用硬编码配置。

**后续优化建议**:
1. 修改原脚本从配置文件读取配置
2. 实现配置热重载功能
3. 添加更多监控指标

## 📝 API端点

### 配置相关
- `GET /api/config` - 获取配置
- `POST /api/config` - 更新配置

### 状态相关
- `GET /api/status` - 获取系统状态
- `POST /api/start-ai` - 启动AI服务器
- `POST /api/stop-ai` - 停止AI服务器
- `POST /api/start-execution` - 启动执行服务器
- `POST /api/stop-execution` - 停止执行服务器

### 数据相关
- `GET /api/messages` - 获取消息列表
- `GET /api/trades` - 获取交易记录
- `GET /api/logs/stream` - 实时日志流（SSE）

### 测试相关
- `POST /api/test-webhook` - 测试Webhook

## 🎨 界面预览

- 现代化的渐变色设计
- 响应式布局，支持不同屏幕尺寸
- 实时状态指示器
- 流畅的标签页切换

## ⚠️ 注意事项

1. **端口占用**: Web服务器使用8080端口，确保端口未被占用
2. **服务依赖**: 需要AI服务器(5555)和执行服务器(6666)才能完整使用
3. **配置安全**: API密钥等敏感信息会保存在本地配置文件中，请注意安全

## 🔄 后续计划

- [ ] 实现配置热重载（无需重启服务）
- [ ] 添加更多统计图表
- [ ] 实现消息搜索和过滤
- [ ] 添加配置导入/导出功能
- [ ] 实现多用户权限管理
