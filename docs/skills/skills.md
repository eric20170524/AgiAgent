这里为您提供这 5 个分类的 `skill.md` 示例模板。每个模板都针对特定的场景，展示了除了 `curl` 之外的多种代码和逻辑表达方式。

---

### 1. 网络与 API 交互 (Web & API)
**场景：调用外部服务获取实时天气数据**

```markdown
    # Skill: 获取指定城市实时天气

    ## 1. 技能简介
    通过调用 OpenWeatherMap API，获取指定城市的当前天气情况（温度、湿度、天气描述）。

    ## 2. 技能分类
    - 网络与 API 交互

    ## 3. 参数说明
    | 参数名 | 类型 | 必填 | 描述 |
    | :--- | :--- | :--- | :--- |
    | `city` | String | 是 | 城市名称 (例如: `Beijing`, `London`) |
    | `api_key` | String | 是 | OpenWeather API Key |

    ## 4. 实现方式 (Python)
    使用 Python 的 `requests` 库进行调用：

    ```python
    import requests

    def get_weather(city: str, api_key: str) -> dict:
        url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={api_key}&units=metric&lang=zh_cn"
        response = requests.get(url)
        
        if response.status_code == 200:
            data = response.json()
            return {
                "city": city,
                "temperature": data["main"]["temp"],
                "description": data["weather"][0]["description"]
            }
        else:
            raise Exception(f"获取天气失败: {response.text}")
    ```

    ## 5. 预期输出
    ```json
    {
    "city": "Beijing",
    "temperature": 22.5,
    "description": "晴"
    }
    ```
```

---

### 2. 系统与命令行 (System & CLI)
**场景：检查服务器磁盘空间并清理临时文件**

```markdown
    # Skill: 磁盘空间监控与清理

    ## 1. 技能简介
    检查 Linux 系统的根目录磁盘使用率，如果超过设定阈值（默认 80%），则自动清理 `/tmp` 目录下的旧文件。

    ## 2. 技能分类
    - 系统与命令行

    ## 3. 参数说明
    | 参数名 | 类型 | 必填 | 描述 |
    | :--- | :--- | :--- | :--- |
    | `threshold` | Integer | 否 | 触发清理的磁盘使用率百分比阈值 (默认: 80) |

    ## 4. 实现方式 (Bash Shell)

    ```bash
    #!/bin/bash

    # 默认阈值为 80
    THRESHOLD=${1:-80}

    # 获取根目录的使用率百分比
    USAGE=$(df / | grep / | awk '{ print $5}' | sed 's/%//g')

    echo "当前磁盘使用率: ${USAGE}%"

    if [ "$USAGE" -gt "$THRESHOLD" ]; then
        echo "警告：磁盘使用率超过 ${THRESHOLD}%，开始清理 /tmp 目录超过 7 天的文件..."
        # 查找并删除 /tmp 下超过 7 天的文件
        find /tmp -type f -mtime +7 -exec rm -f {} \;
        echo "清理完成。"
    else
        echo "磁盘空间充足，无需清理。"
    fi
    ```

    ## 5. 预期输出
    > 当前磁盘使用率: 85%
    > 警告：磁盘使用率超过 80%，开始清理 /tmp 目录超过 7 天的文件...
    > 清理完成。
```

---

### 3. 数据处理与分析 (Data Processing)
**场景：从数据库提取高价值客户名单**

```markdown
    # Skill: 提取高价值客户 (VIP) 名单

    ## 1. 技能简介
    在数据库中查询过去 30 天内消费总额超过指定金额的用户，并导出为结构化数据供后续营销使用。

    ## 2. 技能分类
    - 数据处理与分析

    ## 3. 参数说明
    | 参数名 | 类型 | 必填 | 描述 |
    | :--- | :--- | :--- | :--- |
    | `min_amount` | Float | 是 | 最小消费总额 (例如: 1000.00) |
    | `days` | Integer | 否 | 统计的时间范围/天数 (默认: 30) |

    ## 4. 实现方式 (SQL)

    ```sql
    -- 适用于 PostgreSQL / MySQL
    SELECT 
        u.user_id,
        u.username,
        u.email,
        SUM(o.total_amount) as total_spent
    FROM 
        users u
    JOIN 
        orders o ON u.user_id = o.user_id
    WHERE 
        o.created_at >= CURRENT_DATE - INTERVAL '30 days'
        AND o.status = 'COMPLETED'
    GROUP BY 
        u.user_id, u.username, u.email
    HAVING 
        SUM(o.total_amount) >= 1000.00
    ORDER BY 
        total_spent DESC;
    ```

    ## 5. 预期输出 (表格形式)
    | user_id | username | email | total_spent |
    | :--- | :--- | :--- | :--- |
    | 1042 | alice_smith | alice@example.com | 3450.50 |
    | 893 | bob_jones | bob@example.com | 1200.00 |
```

---

### 4. 代码执行与逻辑 (Code Execution)
**场景：生成高强度随机密码**

```markdown
    # Skill: 生成安全随机密码

    ## 1. 技能简介
    根据用户要求的长度和字符复杂度，生成一个安全的随机密码（包含大小写字母、数字和特殊字符）。

    ## 2. 技能分类
    - 代码执行与逻辑

    ## 3. 参数说明
    | 参数名 | 类型 | 必填 | 描述 |
    | :--- | :--- | :--- | :--- |
    | `length` | Integer | 否 | 密码长度 (默认: 16，最小: 8) |
    | `include_symbols`| Boolean | 否 | 是否包含特殊符号 (默认: true) |

    ## 4. 实现方式 (Node.js / JavaScript)

    ```javascript
    const crypto = require('crypto');

    function generatePassword(length = 16, includeSymbols = true) {
        if (length < 8) throw new Error("密码长度至少为 8");

        const chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
        const symbols = "!@#$%^&*()_+~`|}{[]:;?><,./-=";
        
        let allowedChars = chars;
        if (includeSymbols) allowedChars += symbols;

        let password = "";
        for (let i = 0; i < length; i++) {
            const randomIndex = crypto.randomInt(0, allowedChars.length);
            password += allowedChars[randomIndex];
        }
        
        return password;
    }

    // 执行
    console.log(generatePassword(12, true));
    ```

    ## 5. 预期输出
    > `aB3#kL9@zX1$`
```

---

### 5. AI 与自然语言处理 (AI & NLP)
**场景：商品评论情感分析与摘要**

```markdown
    # Skill: 评论情感分析与要点提取

    ## 1. 技能简介
    接收一段用户评论，利用大语言模型（LLM）判断其情感倾向（正面/负面/中性），并提取出用户最关注的 3 个核心要点。

    ## 2. 技能分类
    - AI 与自然语言处理

    ## 3. 参数说明
    | 参数名 | 类型 | 必填 | 描述 |
    | :--- | :--- | :--- | :--- |
    | `review_text` | String | 是 | 用户评价的原始文本 |

    ## 4. 实现方式 (Prompt Template)
    在 AI Agent 框架中，此类 Skill 通常表现为一个系统提示词（System Prompt）模板：

    ```text
    你是一个专业的数据分析师。请分析以下用户评论，并以 JSON 格式返回结果。

    输入评论：
    """
    {{review_text}}
    """

    分析要求：
    1. sentiment: 判断情感倾向（Positive, Negative, Neutral）。
    2. key_points: 提取用户提到的最多 3 个核心要点（数组格式）。

    返回格式示例：
    {
    "sentiment": "Positive",
    "key_points": ["电池续航好", "屏幕清晰", "发货速度慢"]
    }
    ```

    ## 5. 预期输出 (JSON)
    ```json
    {
    "sentiment": "Negative",
    "key_points": ["客服态度差", "包装破损", "退款流程繁琐"]
    }
    ```
```