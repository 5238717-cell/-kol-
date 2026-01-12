// 全局变量
let statusInterval = null;
let logsEventSource = null;

// 初始化
document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    initButtons();
    loadConfig();
    startStatusCheck();
});

// 标签页切换
function initTabs() {
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const tabName = btn.dataset.tab;
            
            // 更新按钮状态
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            
            // 更新内容显示
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            document.getElementById(tabName).classList.add('active');
            
            // 根据标签页加载数据
            if (tabName === 'messages') {
                loadMessages();
            } else if (tabName === 'trades') {
                loadTrades();
            } else if (tabName === 'logs') {
                startLogsStream();
            } else {
                stopLogsStream();
            }
        });
    });
}

// 按钮事件
function initButtons() {
    // 服务控制
    document.getElementById('start-ai').addEventListener('click', () => {
        fetch('/api/start-ai', { method: 'POST' })
            .then(r => r.json())
            .then(data => showToast(data.message, data.status === 'success' ? 'success' : 'error'));
    });
    
    document.getElementById('stop-ai').addEventListener('click', () => {
        fetch('/api/stop-ai', { method: 'POST' })
            .then(r => r.json())
            .then(data => showToast(data.message, data.status === 'success' ? 'success' : 'error'));
    });
    
    document.getElementById('start-execution').addEventListener('click', () => {
        fetch('/api/start-execution', { method: 'POST' })
            .then(r => r.json())
            .then(data => showToast(data.message, data.status === 'success' ? 'success' : 'error'));
    });
    
    document.getElementById('stop-execution').addEventListener('click', () => {
        fetch('/api/stop-execution', { method: 'POST' })
            .then(r => r.json())
            .then(data => showToast(data.message, data.status === 'success' ? 'success' : 'error'));
    });
    
    // 配置
    document.getElementById('save-config').addEventListener('click', saveConfig);
    document.getElementById('load-config').addEventListener('click', loadConfig);
    
    // 消息和交易
    document.getElementById('refresh-messages').addEventListener('click', loadMessages);
    document.getElementById('refresh-trades').addEventListener('click', loadTrades);
    
    // 测试
    document.getElementById('test-webhook').addEventListener('click', testWebhook);
    
    // 日志
    document.getElementById('clear-logs').addEventListener('click', () => {
        document.getElementById('logs-content').innerHTML = '';
    });
}

// 加载配置
function loadConfig() {
    fetch('/api/config')
        .then(r => r.json())
        .then(config => {
            // AI配置
            document.getElementById('api-key').value = config.ai_config.api_key || '';
            document.getElementById('base-url').value = config.ai_config.base_url || '';
            document.getElementById('model-name').value = config.ai_config.model_name || '';
            document.getElementById('buffer-delay').value = config.ai_config.buffer_delay || 60;
            document.getElementById('proxy-url').value = config.ai_config.proxy_url || '';
            
            // KOL配置
            document.getElementById('kol-premium').value = config.kol_config.premium.join(', ') || '';
            document.getElementById('kol-ordinary').value = config.kol_config.ordinary.join(', ') || '';
            document.getElementById('kol-mediocre').value = config.kol_config.mediocre.join(', ') || '';
            document.getElementById('kol-btc-whitelist').value = config.kol_config.btc_whitelist.join(', ') || '';
            
            // 交易配置
            document.getElementById('base-position-pct').value = config.trading_config.base_position_pct || 0.04;
            document.getElementById('max-lev-mainstream').value = config.trading_config.max_lev_mainstream || 50;
            document.getElementById('max-lev-altcoin').value = config.trading_config.max_lev_altcoin || 10;
            document.getElementById('chase-threshold').value = config.trading_config.chase_threshold || 0.01;
            document.getElementById('default-sl-pct').value = config.trading_config.default_sl_pct || 0.07;
            
            // 交易所配置
            if (config.exchange_config.okx) {
                document.getElementById('okx-enabled').checked = config.exchange_config.okx.enabled || false;
                document.getElementById('okx-apikey').value = config.exchange_config.okx.apiKey || '';
                document.getElementById('okx-secret').value = config.exchange_config.okx.secret || '';
                document.getElementById('okx-password').value = config.exchange_config.okx.password || '';
            }
            
            if (config.exchange_config.bitget) {
                document.getElementById('bitget-enabled').checked = config.exchange_config.bitget.enabled || false;
                document.getElementById('bitget-apikey').value = config.exchange_config.bitget.apiKey || '';
                document.getElementById('bitget-secret').value = config.exchange_config.bitget.secret || '';
                document.getElementById('bitget-password').value = config.exchange_config.bitget.password || '';
            }
            
            showToast('配置加载成功', 'success');
        })
        .catch(err => {
            showToast('加载配置失败: ' + err.message, 'error');
        });
}

// 保存配置
function saveConfig() {
    const config = {
        ai_config: {
            api_key: document.getElementById('api-key').value,
            base_url: document.getElementById('base-url').value,
            model_name: document.getElementById('model-name').value,
            buffer_delay: parseInt(document.getElementById('buffer-delay').value),
            proxy_url: document.getElementById('proxy-url').value
        },
        kol_config: {
            premium: document.getElementById('kol-premium').value.split(',').map(s => s.trim()).filter(s => s),
            ordinary: document.getElementById('kol-ordinary').value.split(',').map(s => s.trim()).filter(s => s),
            mediocre: document.getElementById('kol-mediocre').value.split(',').map(s => s.trim()).filter(s => s),
            btc_whitelist: document.getElementById('kol-btc-whitelist').value.split(',').map(s => s.trim()).filter(s => s)
        },
        trading_config: {
            base_position_pct: parseFloat(document.getElementById('base-position-pct').value),
            max_lev_mainstream: parseInt(document.getElementById('max-lev-mainstream').value),
            max_lev_altcoin: parseInt(document.getElementById('max-lev-altcoin').value),
            chase_threshold: parseFloat(document.getElementById('chase-threshold').value),
            default_sl_pct: parseFloat(document.getElementById('default-sl-pct').value)
        },
        exchange_config: {
            okx: {
                enabled: document.getElementById('okx-enabled').checked,
                apiKey: document.getElementById('okx-apikey').value,
                secret: document.getElementById('okx-secret').value,
                password: document.getElementById('okx-password').value
            },
            bitget: {
                enabled: document.getElementById('bitget-enabled').checked,
                apiKey: document.getElementById('bitget-apikey').value,
                secret: document.getElementById('bitget-secret').value,
                password: document.getElementById('bitget-password').value
            }
        }
    };
    
    fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config)
    })
        .then(r => r.json())
        .then(data => {
            showToast(data.message, data.status === 'success' ? 'success' : 'error');
        })
        .catch(err => {
            showToast('保存配置失败: ' + err.message, 'error');
        });
}

// 检查状态
function startStatusCheck() {
    checkStatus();
    statusInterval = setInterval(checkStatus, 3000);
}

function checkStatus() {
    fetch('/api/status')
        .then(r => r.json())
        .then(status => {
            // 更新状态指示器
            const aiStatus = document.getElementById('ai-status');
            const execStatus = document.getElementById('execution-status');
            
            if (status.ai_server) {
                aiStatus.textContent = 'AI服务器 ✓';
                aiStatus.className = 'status-badge online';
            } else {
                aiStatus.textContent = 'AI服务器 ✗';
                aiStatus.className = 'status-badge offline';
            }
            
            if (status.execution_server) {
                execStatus.textContent = '执行服务器 ✓';
                execStatus.className = 'status-badge online';
            } else {
                execStatus.textContent = '执行服务器 ✗';
                execStatus.className = 'status-badge offline';
            }
            
            // 更新状态信息
            const statusInfo = document.getElementById('status-info');
            statusInfo.innerHTML = `
                <p><strong>AI服务器:</strong> ${status.ai_server ? '运行中' : '已停止'} (端口 ${status.ai_port})</p>
                <p><strong>执行服务器:</strong> ${status.execution_server ? '运行中' : '已停止'} (端口 ${status.execution_port})</p>
            `;
        })
        .catch(err => console.error('状态检查失败:', err));
}

// 加载消息
function loadMessages() {
    fetch('/api/messages?count=50')
        .then(r => r.json())
        .then(data => {
            const container = document.getElementById('messages-list');
            if (data.messages.length === 0) {
                container.innerHTML = '<p>暂无消息</p>';
                return;
            }
            
            container.innerHTML = data.messages.map(msg => `
                <div class="message-item">
                    <div class="time">${msg.time || ''}</div>
                    <div class="content">${escapeHtml(msg.content || '')}</div>
                </div>
            `).join('');
        })
        .catch(err => {
            document.getElementById('messages-list').innerHTML = '<p>加载失败: ' + err.message + '</p>';
        });
}

// 加载交易记录
function loadTrades() {
    fetch('/api/trades?count=50')
        .then(r => r.json())
        .then(data => {
            const container = document.getElementById('trades-list');
            if (data.trades.length === 0) {
                container.innerHTML = '<p>暂无交易记录</p>';
                return;
            }
            
            container.innerHTML = data.trades.map(trade => `
                <div class="trade-item">
                    <div class="content">${escapeHtml(trade.log || '')}</div>
                    ${trade.details ? trade.details.map(d => `<div class="time">${escapeHtml(d)}</div>`).join('') : ''}
                </div>
            `).join('');
        })
        .catch(err => {
            document.getElementById('trades-list').innerHTML = '<p>加载失败: ' + err.message + '</p>';
        });
}

// 日志流
function startLogsStream() {
    stopLogsStream();
    
    logsEventSource = new EventSource('/api/logs/stream');
    const logsContent = document.getElementById('logs-content');
    
    logsEventSource.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.content) {
                const lines = data.content.split('\n');
                lines.forEach(line => {
                    if (line.trim()) {
                        const logLine = document.createElement('div');
                        logLine.className = 'log-line';
                        logLine.textContent = line;
                        logsContent.appendChild(logLine);
                        logsContent.scrollTop = logsContent.scrollHeight;
                    }
                });
            }
        } catch (e) {
            console.error('解析日志失败:', e);
        }
    };
    
    logsEventSource.onerror = (err) => {
        console.error('日志流错误:', err);
    };
}

function stopLogsStream() {
    if (logsEventSource) {
        logsEventSource.close();
        logsEventSource = null;
    }
}

// 测试Webhook
function testWebhook() {
    const kol = document.getElementById('test-kol').value;
    const content = document.getElementById('test-content').value;
    
    if (!kol || !content) {
        showToast('请填写KOL名称和消息内容', 'error');
        return;
    }
    
    fetch('/api/test-webhook', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            author: kol,
            content: content,
            images: [],
            timestamp: new Date().toISOString()
        })
    })
        .then(r => r.json())
        .then(data => {
            showToast(data.status === 'success' ? '测试消息发送成功' : '发送失败: ' + data.message, 
                     data.status === 'success' ? 'success' : 'error');
        })
        .catch(err => {
            showToast('发送失败: ' + err.message, 'error');
        });
}

// 工具函数
function showToast(message, type = '') {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = `toast ${type} show`;
    
    setTimeout(() => {
        toast.classList.remove('show');
    }, 3000);
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
