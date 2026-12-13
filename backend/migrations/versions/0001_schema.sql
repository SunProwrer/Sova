CREATE TABLE access_types (
	code VARCHAR(24) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE answer_types (
	code VARCHAR(24) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE quiz_statuses (
	code VARCHAR(24) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE session_statuses (
	code VARCHAR(24) NOT NULL, 
	PRIMARY KEY (code)
);

CREATE TABLE users (
	id SERIAL NOT NULL, 
	login VARCHAR(80) NOT NULL, 
	password_hash VARCHAR(250) NOT NULL, 
	created_at FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (login)
);

CREATE TABLE quizzes (
	id SERIAL NOT NULL, 
	owner_id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	access VARCHAR(24) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	room_secret TEXT, 
	seconds INTEGER, 
	created_at FLOAT NOT NULL, 
	deleted BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id), 
	FOREIGN KEY(access) REFERENCES access_types (code), 
	FOREIGN KEY(status) REFERENCES quiz_statuses (code)
);

CREATE INDEX ix_quizzes_owner_id ON quizzes (owner_id);

CREATE TABLE game_sessions (
	id SERIAL NOT NULL, 
	quiz_id INTEGER NOT NULL, 
	owner_id INTEGER NOT NULL, 
	room_code VARCHAR(6), 
	original_code VARCHAR(6) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	access VARCHAR(24) NOT NULL, 
	room_secret TEXT, 
	snapshot JSON NOT NULL, 
	current INTEGER NOT NULL, 
	revealed BOOLEAN NOT NULL, 
	deadline FLOAT, 
	remaining FLOAT, 
	created_at FLOAT NOT NULL, 
	started_at FLOAT, 
	ended_at FLOAT, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(quiz_id) REFERENCES quizzes (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id), 
	UNIQUE (room_code), 
	FOREIGN KEY(status) REFERENCES session_statuses (code), 
	FOREIGN KEY(access) REFERENCES access_types (code)
);

CREATE INDEX ix_game_sessions_owner_id ON game_sessions (owner_id);

CREATE INDEX ix_game_sessions_quiz_id ON game_sessions (quiz_id);

CREATE TABLE questions (
	id SERIAL NOT NULL, 
	quiz_id INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	image VARCHAR(200), 
	answer_type VARCHAR(24) NOT NULL, 
	points INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (quiz_id, position), 
	FOREIGN KEY(quiz_id) REFERENCES quizzes (id) ON DELETE CASCADE, 
	FOREIGN KEY(answer_type) REFERENCES answer_types (code)
);

CREATE INDEX ix_questions_quiz_id ON questions (quiz_id);

CREATE TABLE answer_options (
	id SERIAL NOT NULL, 
	question_id INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	image VARCHAR(200), 
	correct BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (question_id, position), 
	FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE CASCADE
);

CREATE INDEX ix_answer_options_question_id ON answer_options (question_id);

CREATE TABLE participants (
	id SERIAL NOT NULL, 
	session_id INTEGER NOT NULL, 
	name VARCHAR(60) NOT NULL, 
	score INTEGER NOT NULL, 
	joined_at FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (session_id, name), 
	FOREIGN KEY(session_id) REFERENCES game_sessions (id)
);

CREATE INDEX ix_participants_session_id ON participants (session_id);

CREATE TABLE participant_answers (
	id SERIAL NOT NULL, 
	participant_id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	question_index INTEGER NOT NULL, 
	selected JSON NOT NULL, 
	correct BOOLEAN NOT NULL, 
	points INTEGER NOT NULL, 
	answered_at FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (participant_id, question_index), 
	FOREIGN KEY(participant_id) REFERENCES participants (id), 
	FOREIGN KEY(session_id) REFERENCES game_sessions (id)
);

CREATE INDEX ix_participant_answers_participant_id ON participant_answers (participant_id);

CREATE INDEX ix_participant_answers_session_id ON participant_answers (session_id);

INSERT INTO access_types (code) VALUES ('public'), ('private');

INSERT INTO quiz_statuses (code) VALUES ('draft'), ('published');

INSERT INTO session_statuses (code) VALUES ('lobby'), ('running'), ('paused'), ('finished'), ('cancelled');

INSERT INTO answer_types (code) VALUES ('text'), ('image');
