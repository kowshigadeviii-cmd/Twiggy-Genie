Twiggy Genie – AI-Powered Food Ordering System

1. Project Overview

Twiggy Genie is an AI-powered food ordering web application designed to simplify the food ordering experience. It uses an intelligent AI agent to understand customer requests, recommend food items, manage carts, and support order placement.

2. System Architecture

The application follows a modular frontend, backend, database, and AI-agent architecture.

Main Components

1. Frontend

- User-friendly food ordering interface.
- Food menu and product display.
- AI chat and ordering interface.
- Add-to-cart and cart management.
- Customer details and checkout.

2. Backend

- Handles application business logic.
- Processes frontend API requests.
- Manages food products and orders.
- Handles cart operations.
- Connects the AI agent with ordering functionality.
- Performs input validation and error handling.

3. Database

- Stores product information.
- Maintains customer information.
- Stores cart and order details.
- Supports order history and status management.

4. AI Agent

- Understands natural-language food requests.
- Identifies requested food items.
- Supports food recommendations.
- Helps simplify the ordering process.

3. Application Workflow

1. Customer opens Twiggy Genie.
2. Customer interacts with the food ordering interface.
3. AI agent processes the customer's request.
4. Relevant food items are displayed.
5. Customer selects food items.
6. Selected items are added to the cart.
7. Cart quantities and totals are updated.
8. Customer enters delivery information.
9. Backend validates the order.
10. Order is created and confirmation is displayed.

4. Data Flow

Customer
↓
Frontend Application
↓
Backend API
↓
AI Agent / Business Logic
↓
Database
↓
Cart Management
↓
Checkout and Order Processing
↓
Order Confirmation

5. Core Functional Modules

- User interaction and food browsing.
- AI-powered food ordering.
- Product and menu management.
- Add-to-cart and quantity management.
- Customer checkout.
- Order creation and management.
- Price and input validation.

6. Security and Reliability

- Validate customer inputs.
- Protect API credentials using environment variables.
- Handle API errors appropriately.
- Secure sensitive customer information.
- Validate product availability and order totals on the backend.

7. Deployment Architecture

The application is intended for public deployment using Vercel.

- Frontend: Deployed application interface.
- Backend: Hosted through a compatible backend deployment or supported serverless functions.
- Database: Configured cloud database.
- AI Integration: Configured AI service and environment variables.

8. Future Enhancements

- Secure online payment integration.
- Real-time order tracking.
- Voice-based food ordering.
- Group ordering.
- Personalized food recommendations.
- Multilingual ordering support.

9. Conclusion

Twiggy Genie combines AI-powered interactions with a structured food ordering workflow to provide a convenient and user-friendly ordering experience. Its modular architecture supports future improvements, scalability, and additional integrations.

Project: Twiggy Genie
Challenge: India AI Open – Round 2
Developer: Kowshiga Devi S