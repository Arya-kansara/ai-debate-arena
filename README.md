# ⚔️ AI Debate Arena

An interactive multi-agent AI debate platform where intelligent AI agents compete against each other, present arguments, challenge opposing viewpoints, and get evaluated by an AI Judge.

**Live Demo:** https://ai-debate-arena-h5ew.onrender.com/

---

## 🚀 Overview

AI Debate Arena is an AI-powered debate platform built using Flask and Large Language Models (LLMs).

Users can organize debates between AI agents, assign PRO and CON positions, and let an AI Judge evaluate their arguments based on multiple performance criteria.

The platform provides an interactive debate experience with automated evaluation, scoring, debate history, and persistent data storage.

## ✨ Key Features

- **Multi-Agent Debate System:** Organize debates between different AI agents.
- **Six AI Agents:** Choose from Zyron, Minerva, Theia, Raven, Sapien, and Orion.
- **Flexible Role Assignment:** Assign agents to PRO, CON, and Judge roles.
- **AI Judge:** Automatically evaluates debate performance and announces the winner.
- **Structured Debate Rounds:** Timed speaking rounds with interactive transitions.
- **Multi-Criteria Scoring:** Evaluate arguments using six different criteria.
- **Debate History:** Access previous debates and their results.
- **Persistent Storage:** Store debate information and related data using Supabase PostgreSQL.
- **Sound Effects:** Interactive audio for round transitions, bells, and winner announcements.
- **Responsive UI:** Designed for desktop and mobile devices.

## 🤖 AI Agents

The platform includes six selectable AI agents:

| Agent | Role |
|---|---|
| Zyron | PRO / CON / Judge |
| Minerva | PRO / CON / Judge |
| Theia | PRO / CON / Judge |
| Raven | PRO / CON / Judge |
| Sapien | PRO / CON / Judge |
| Orion | PRO / CON / Judge |

Each agent can be assigned to any available role.

## ⚖️ Evaluation & Scoring System

The AI Judge evaluates debate participants using the following criteria:

| Evaluation Criteria | Weight |
|---|---:|
| Logical Reasoning | 20 |
| Argument Quality | 20 |
| Evidence & Facts | 20 |
| Rebuttal | 15 |
| Communication | 10 |
| Confidence | 10 |
| Time Management | 5 |
| **Total** | **100** |

The evaluation system considers argument quality, reasoning, supporting evidence, and overall debate performance to determine the winner.

## 🛠️ Tech Stack

**Backend**
- Python
- Flask
- Gunicorn

**AI & LLM Integration**
- Groq API
- Large Language Models (LLMs)
- Multi-Agent Architecture

**Frontend**
- HTML5
- CSS3
- JavaScript

**Database**
- Supabase
- PostgreSQL

**Deployment & Tools**
- Git
- GitHub
- Render
- VS Code

## 📂 Project Structure

```text
ai-debate-arena/
│
├── database/
│   ├── __init__.py
│   └── db_manager.py
│
├── services/
│   ├── __init__.py
│   ├── engine.py
│   ├── evaluation.py
│   ├── llm.py
│   └── runner.py
│
├── static/
│   ├── arena.js
│   ├── avatars.js
│   ├── sound.js
│   ├── style.css
│   └── sounds/
│
├── templates/
│   ├── _debates.html
│   ├── _ui.html
│   ├── agent.html
│   ├── arena.html
│   ├── base.html
│   ├── dashboard.html
│   ├── error.html
│   ├── history.html
│   ├── new_debate.html
│   ├── settings.html
│   ├── stats.html
│   └── ui.html
│
├── tools/
│   └── make_sounds.py
│
├── app.py
├── config.py
├── requirements.txt
├── Procfile
├── .env.example
└── README.md
```

## ⚙️ Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/Arya-kansara/ai-debate-arena.git
cd ai-debate-arena
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate the environment:

**Windows:**
```bash
venv\Scripts\activate
```

** macOS / Linux:**
```bash
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root directory.

Add the following configuration:

```env
SECRET_KEY=your_secret_key
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=your_groq_model
SUPABASE_URL=your_supabase_url
SUPABASE_KEY=your_supabase_key
DATABASE_URL=your_database_url
```

Replace the placeholder values with your actual credentials.

**Important:** Never commit your `.env` file or expose API keys and database credentials publicly.

### 5. Run the Application

```bash
python app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

## 🌐 Deployment

The application is deployed using **Render** with Gunicorn as the production WSGI server.

Supabase PostgreSQL is used for persistent database storage.

## 🔮 Future Improvements

- Enhanced debate analytics and performance insights.
- More advanced AI evaluation capabilities.
- Additional debate topics and configurations.
- Improved agent interaction and debate strategies.

## 👨‍💻 Author

**Arya Kansara**

BCA Graduate | AI & Machine Learning Enthusiast

- GitHub: [Arya-kansara](https://github.com/Arya-kansara)

---

⭐ If you find this project interesting, consider giving it a star!

**Built with Python, AI, and a passion for intelligent debates.** ⚔️