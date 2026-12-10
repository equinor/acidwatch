![Build and deploy to Radix](https://api.radix.equinor.com/api/v1/applications/acidwatch/environments/dev/buildstatus)
![Promote prod environment](https://api.radix.equinor.com/api/v1/applications/acidwatch/environments/prod/buildstatus?pipeline=promote)

# AcidWatch

AcidWatch is a portal for tools that calculate and predict chemical reactions in
CO<sub>2</sub> streams. It is essential for advancing and scaling carbon capture
and storage (CCS) technologies. The goal of AcidWatch is to democratize and open
up the discussion around CO<sub>2</sub> impurities and provide a reliable
resource for researchers, chemists, and industry professionals in the CCS
domain.

## Using

The production version of AcidWatch is found at https://acidwatch.radix.equinor.com/ . Some features require an Equinor account with appropriate accesses.

## Developing

AcidWatch uses Python in the backend and Javascript in the frontend.

### Running with Docker Compose

The quickest way to get the full stack running locally is via [Docker
Compose](https://docs.docker.com/compose/). From the repository root:

```sh
# Create the (optional) env files used by the containers
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

# Build and start both services
docker compose up --build
```

This starts:

- the frontend at http://localhost:5173
- the backend at http://localhost:8000 (REST docs at http://localhost:8000/api/docs)
- Jaeger at http://localhost:16686, showing traces from the backend and the workers

The frontend forwards everything under `/api` to the backend, so the browser
only needs http://localhost:5173.

Stop the stack with `Ctrl-C`, or run `docker compose down` if you started it
with `-d`. The Compose setup uses [`backend/Dockerfile.local`](./backend/Dockerfile.local)
and [`frontend/Dockerfile.local`](./frontend/Dockerfile.local), which run the
services in development mode with hot reload.

If you'd rather run the services directly on your host, follow the Backend and
Frontend sections below.

### Backend

The backend is written using FastAPI and SQLAlchemy.

Using uv, install AcidWatch's backend using the following command:

```sh
uv sync
```

Then, run the backend in development mode using the following command:

```sh
uv run python -m acidwatch_api
```

To change the settings, first copy `backend/.env.example` to `backend/.env` and
then modify it to suit your needs.

To install and run a production build of the backend, refer to [the backend
Dockerfile](./backend/Dockerfile). That image also contains the built frontend
and serves it from the same address as the API.

The REST API lives under `/api`. Explore the auto-generated documentation at
http://localhost:8000/api/docs

The backend has no list of models of its own. It shows the models whose
[workers](#workers) are running, so start at least one worker to have
something to simulate with.

#### SQLite

By default, AcidWatch uses an in-memory SQLite database. It requires no
additional installation or setup, but will reset whenever the backend is
restarted.

To enable a persistent SQLite database, set `ACIDWATCH_DATABASE` in
`backend/.env` file. For example, adding the following will create a `test.db`
file in the directory from which `acidwatch-api` is ran:

```sh
ACIDWATCH_DATABASE=sqlite:///test.db
```

> [!TIP]
> Database migration aren't applied to SQLite. If mysterious database errors
> occur, delete your database file and restart.

#### PostgreSQL

AcidWatch uses a PostgreSQL database in production.

First, ensure that the backend is installed with the `pg` (PostgreSQL) optional
dependency group. This installs the recommended SQLAlchemy driver:

```sh
uv sync --package acidwatch-api --extra pg
```

Then, set the `ACIDWATCH_DATABASE` as described in the [SQLite section](#SQLite) to the following:

```sh
# Over TCP/IP
ACIDWATCH_DATABASE=postgresql://[username]:[password]@[hostname]:[port]/[database]

# Over UNIX sockets
ACIDWATCH_DATABASE=postgresql:///[database]?host=[path]

# For example:
ACIDWATCH_DATABASE=postgresql://postgres:password@localhost:5432/acidwatch
```

AcidWatch uses SQLAlchemy's Alembic to handle migrations. Run `uv run alembic upgrade head` to migrate the database to the current schema.

Don't have a postgres running? Here's a simple docker setup, that will create the necessary
database to work with the example above:

```sh
docker run -e POSTGRES_PASSWORD=password -e POSTGRES_DB=acidwatch -p 5432:5432 postgres
```

#### Other databases & related material

For other databases, refer to SQLAlchemy documentation on how to create

### Workers

Each worker is an independent uv project with its own lockfile and virtual
environment. From a worker directory, install and test only that worker:

```sh
cd workers/example
uv sync
uv run pytest
```

The worker projects use local path sources for the shared messaging, model, and
runtime packages. Their third-party dependencies are resolved independently, so
dependency conflicts in one worker do not affect the backend or other workers.
See the [example worker](./workers/example/README.md) for the contributor
workflow and standalone execution interface.

### Frontend

The frontend uses Vite and React. Components are provided by the official
[Equinor Design System](https://eds.equinor.com) React library.

```sh
# Copy the .env file
cp frontend/.env.example frontend/.env

# then install
npm -C frontend install
```

To run, ensure that the backend is running on port 8000 and then:

```sh
npm -C frontend run dev
```

The application is now available at http://localhost:5173. The dev server
forwards `/api` to the backend; set `API_PROXY_TARGET` if the backend is not at
http://localhost:8000.

## Considerations

### Debugging in Visual Studio Code

If using VS Code it is recommended to run backend in a different instances of VS Code. This will avoid a lot of hazzle configuring and running correct python virtual environment etc.

### Deployment

GitHub Actions Workflows are used for building, testing and deploying AcidWatch to Radix.

Tests are run on every push, and deployment to dev environment are done on merge to main branch.

Deployment to prod environment is for now done manually in Radix console.

### GitHub Codespaces

If someone fancies using codespaces and wants to break out of the tedious local setup then following steps can be followed.

#### 1. Setup frontend

Open a terminal and write following commands to run frontend.

```sh
cd frontend
npm run dev
```

#### 2. Setup backend

Open another terminal and run the backend with uv:

```sh
uv sync
uv run python -m acidwatch_api
```

#### 3. Toggle port visibility

Kudos! Now frontend is running on port 5173, and backend is on 8000. Open the forwarded port 5173; the frontend reaches the backend by itself.

