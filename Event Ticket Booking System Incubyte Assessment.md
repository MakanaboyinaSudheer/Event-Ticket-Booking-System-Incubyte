# TDD Kata: Event Ticket Booking System

## Objective

The goal of this kata is to design, build, and test a full-stack Event Ticket Booking System. This project will test your skills in API development, database management, frontend implementation, testing, and modern development workflows, including the use of AI tools.

## Core Requirements

### 1. Backend API (RESTful)

You are to build a robust backend API that will serve as the brain of the application.

- **Technology:** Choose one of the following:
  - Node.js/TypeScript (with Express/NestJS)
  - Python (with Django/FastAPI)
  - Ruby (with Rails)
- **Database:** Connect the application to a database, such as PostgreSQL, MongoDB, or SQLite. An in-memory database is not sufficient.

#### User Authentication

- Users must be able to register and log in.
- Implement token-based authentication, such as JWT, to secure protected API endpoints.

#### API Endpoints

##### Authentication

- `POST /api/auth/register`
- `POST /api/auth/login`

##### Events (Protected)

- `POST /api/events`: Add a new event (Admin only).
- `GET /api/events`: View a list of all upcoming events.
- `GET /api/events/search`: Search for events by name, venue, category, date range, or price range.
- `PUT /api/events/:id`: Update an event's details (Admin only).
- `DELETE /api/events/:id`: Delete an event (Admin only).

##### Bookings (Protected)

- `POST /api/events/:id/book`: Book tickets for an event. The request body carries the number of tickets, for example `{ "tickets": 2 }`, and seats available decrease by that amount.
- `POST /api/events/:id/add-seats`: Add seats to an event, for example `{ "seats": 50 }` (Admin only).
- `GET /api/bookings/me`: View the logged-in user's bookings.
- `POST /api/bookings/:id/cancel`: Cancel a booking (only the user who made it).

Each event must have:

- A unique ID
- Event code
- Name
- Venue
- Category, such as concert, conference, sports, or theatre
- Date and time
- Ticket price
- Number of seats available

#### Business Rules

- **Unique event code:** No two events may share an event code. Adding or updating an event with a code that already exists must be rejected with a clear error.
- **Ticket count:** The number of tickets must be a whole number of at least 1 and must not exceed the seats available. Invalid requests must be rejected with a clear error, and seats available must not change.
- **No past events:** An event whose date and time have already passed cannot be booked.
- **Booking record:** Every successful booking must be stored with:
  - The user
  - The event
  - The number of tickets
  - The total price (ticket price at the time of booking multiplied by the number of tickets)
  - The date and time of booking
  - A status of `confirmed` or `cancelled`
- **Cancellation:**
  - Only the user who made a booking can cancel it.
  - Cancellation is allowed only before the event starts.
  - Cancelling marks the booking as cancelled and returns its tickets to the seats available.
  - A booking cannot be cancelled twice.

### 2. Frontend Application

You must build a modern, single-page application (SPA) to interact with your backend API.

- **Technology:** HTML5, CSS3, Tailwind, and React.
- **Functionality:**
  - User registration and login forms.
  - A dashboard or homepage to display all upcoming events.
  - Functionality to search and filter events.
  - A **Book** button on each event that lets the user choose how many tickets to book.
  - The Book button should be disabled if the event is sold out or has already started.
  - A **My Bookings** page listing the logged-in user's bookings.
  - A **Cancel** button for bookings that can still be cancelled.
  - For admin users:
    - Forms/UI to add, update, and delete events.
    - UI to add seats.
- **Design:** Show creativity. The application should be visually appealing, responsive, and provide a great user experience.

## Process and Technical Guidelines

### 1. Test-Driven Development (TDD)

Write tests before implementing functionality. We expect to see a clear **Red-Green-Refactor** pattern in your commit history, especially for the backend logic.

Aim for high test coverage with meaningful test cases.

### 2. Clean Coding Practices

Write clean, readable, and maintainable code.

- Follow SOLID principles and other software design best practices.
- Write well-documented code.
- Use meaningful comments and clear naming conventions.

### 3. Git and Version Control

- Use Git for version control.
- Commit changes frequently.
- Use clear, descriptive messages that narrate the development journey.

### 4. AI Usage Policy (Important)

We believe AI is a critical tool in the modern software development lifecycle. You are encouraged and expected to use AI tools. Transparency is required.

#### AI Co-authorship

For every commit where you use an AI tool for generating boilerplate, writing tests, debugging, or another task, add the AI as a co-author.

At the end of the commit message, add two empty lines, followed by the co-author trailer:

```text
git commit -m "feat: Implement user registration endpoint

Used an AI assistant to generate the initial boilerplate for the
controller and service, then manually added validation logic.


Co-authored-by: AI Tool Name <AI@users.noreply.github.com>"
```

#### README Documentation

The `README.md` file must include a detailed section titled **My AI Usage**. This section must describe:

- Which AI tools you used, such as GitHub Copilot, ChatGPT, or Gemini.
- How you used them. For example:
  - "I used Gemini to brainstorm API endpoint structures."
  - "I asked Copilot to generate unit tests for my service layer."
- Your reflection on how AI impacted your workflow.
- Interview Discussion: Be prepared to discuss your AI usage in detail during the interview. We are interested in how you use these tools effectively and responsibly.

## Deliverables

- A public Git repository link or Git bundle link (refer to "How to submit your assessment").
- A comprehensive `README.md` that includes:
  - A clear explanation of the project.
  - Detailed instructions for setting up and running the project locally, both backend and frontend.
  - Screenshots of the final application in action.
  - The mandatory **My AI Usage** section.
  - A test report showing the results of the test suite.
- Put your AI chat history in a `prompts/` folder at the root of the repository:
  - Export or save every session exactly as the tool exports or saves it.
  - Accepted formats include `.md`, `.json`, `.jsonl`, or `.txt` files.
  - Public share links are also acceptable.
  - Include every session used on this assessment.
  - Do not summarise, edit, or convert the chat history.
  - Summarised or edited history may lead to immediate rejection.
  - Credentials, personal information, and local file paths may be redacted.
  - If a tool cannot export or store its history, paste a complete copy of each conversation into a file in `prompts/` and name the tool.
- Optional: A link to the deployed live application on a platform such as Vercel, Netlify, Heroku, or AWS.

### Fresh Submission

- Start a new repository for this kata.
- Its first commit must be dated after you received this assessment.
- Repositories reused or adapted from earlier Incubyte assessments, for example the Sweet Shop or Car Dealership katas, will be rejected.

**Plagiarism is strictly forbidden.** While AI assistance is encouraged, submitting code copied from other repositories or developers will result in immediate rejection. We want to see your work, augmented by modern tools.

## How to Submit the Assessment

Submit the work using one of the following options.

### Option 1: GitHub Link

Share the link to your public GitHub repository.

### Option 2: Git Bundle

Use a bundle if you prefer not to make the repository public.

A bundle is a single file containing the whole repository, so nobody else can see or copy your code.

1. Commit all your work. Anything not committed will not be included.
2. From the root of the project, create the bundle:

   ```bash
   git bundle create <your-full-name>.bundle --all
   ```

3. Verify the bundle before uploading:

   ```bash
   git bundle verify <your-full-name>.bundle
   ```

   It should report that the bundle is valid.

4. Upload the `.bundle` file to the submission upload link.
